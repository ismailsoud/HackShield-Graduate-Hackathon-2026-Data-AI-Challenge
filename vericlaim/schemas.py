"""Shared data contracts for VeriClaim (frozen at S0 - changes need A + B agreement).

The EvidenceStore serialises to a document that validates against
contracts/evidence-store.schema.json (checked in tests/test_contracts.py).
"""

from __future__ import annotations

import json
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EVIDENCE_ID_PATTERN = r"^ev-[a-z0-9-]+$"
CLAUSE_ID_PATTERN = r"^C-\d{2}$"

SourceType = Literal["form", "image", "pdf", "audio", "contract"]
AttachmentType = Literal["image", "pdf", "audio", "unknown"]

IMAGE_EXT = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
DOCUMENT_EXT = {".pdf", ".txt"}
AUDIO_EXT = {".wav", ".mp3", ".m4a"}


# --------------------------------------------------------------------------- states


class ErrorState(str, Enum):
    """Pipeline-level error states required by ARCHITECTURE.md."""

    INVALID_INPUT = "invalid_input"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    CITATION_INVALID = "citation_invalid"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class AgentStatus(str, Enum):
    OK = "ok"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    INVALID_INPUT = "invalid_input"
    ERROR = "error"  # unexpected exception inside the agent


# --------------------------------------------------------------------------- inputs


class Attachment(BaseModel):
    type: AttachmentType
    path: str

    @classmethod
    def from_path(cls, path: str) -> "Attachment":
        ext = Path(path).suffix.lower()
        if ext in IMAGE_EXT:
            kind: AttachmentType = "image"
        elif ext in DOCUMENT_EXT:
            kind = "pdf"  # "pdf" = any readable document (txt accepted, see DATASETS.md)
        elif ext in AUDIO_EXT:
            kind = "audio"
        else:
            kind = "unknown"
        return cls(type=kind, path=path)


class Policy(BaseModel):
    policy_id: str
    product: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    coverage: list[str] = Field(default_factory=list)
    deductible_eur: float = 0

    @field_validator("coverage", mode="before")
    @classmethod
    def _coverage_as_list(cls, v: Any) -> Any:
        return [v] if isinstance(v, str) else v

    def is_active_on(self, day: date) -> bool:
        if self.effective_from and day < self.effective_from:
            return False
        if self.effective_to and day > self.effective_to:
            return False
        return True


class Incident(BaseModel):
    date: date
    type: str = "collision"
    description: str = ""
    location: str | None = None


class Claim(BaseModel):
    """A claim file. Accepts both repo formats:

    - data/sample-claim/claim.json: typed attachments, nested policy, amount in incident
    - data/synthetic-dataset/claims.json: bare attachment paths, policy_id, top-level amount
    """

    model_config = ConfigDict(extra="ignore")

    claim_id: str
    domain: Literal["auto"] = "auto"
    policy_id: str | None = None
    policy: Policy | None = None  # inline policy (sample-claim format)
    declared_at: datetime | None = None
    incident: Incident
    estimated_amount_eur: float | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    reported_by: str | None = None
    base_dir: Path | None = Field(default=None, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _normalise(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        data["attachments"] = [
            Attachment.from_path(a) if isinstance(a, str) else a for a in data.get("attachments", [])
        ]
        pol = data.get("policy")
        if isinstance(pol, dict):
            data.setdefault("policy_id", pol.get("policy_id"))
        inc = data.get("incident")
        if isinstance(inc, dict) and data.get("estimated_amount_eur") is None:
            data["estimated_amount_eur"] = inc.get("estimated_amount_eur")
        return data

    def resolve(self, attachment: Attachment) -> Path:
        """Absolute path of an attachment (relative to the claim file's folder)."""
        p = Path(attachment.path)
        return p if p.is_absolute() or self.base_dir is None else (self.base_dir / p).resolve()


def load_claims(path: str | Path) -> list[Claim]:
    """Load a claim file holding one claim or a list of claims."""
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else [raw]
    return [Claim.model_validate({**c, "base_dir": path.parent.resolve()}) for c in items]


def load_policies(path: str | Path) -> dict[str, Policy]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {p["policy_id"]: Policy.model_validate(p) for p in raw}


# --------------------------------------------------------------------------- evidence


class Evidence(BaseModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    source_type: SourceType
    source_ref: str | None = None
    claim: str
    confidence: float = Field(ge=0, le=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class FraudSignal(BaseModel):
    code: str  # e.g. "estimate_before_incident"
    description: str
    weight: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)

    def as_text(self) -> str:
        return f"{self.code}: {self.description} [{', '.join(self.evidence_ids)}]"


class FraudAssessment(BaseModel):
    score: float = Field(default=0.0, ge=0, le=1)
    signals: list[str] = Field(default_factory=list)  # contract field (strings)
    risk: Literal["low", "medium", "high", "unknown"] = "unknown"
    details: list[FraudSignal] = Field(default_factory=list)  # structured version of `signals`
    assessed: bool = False


class Consistency(BaseModel):
    status: Literal["consistent", "ambiguous", "inconsistent"] = "consistent"
    issues: list[str] = Field(default_factory=list)


class AgentResult(BaseModel):
    agent: str
    status: AgentStatus = AgentStatus.OK
    evidences: list[Evidence] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0


class EvidenceStore(BaseModel):
    """The ONLY input of the arbiter. Extra fields beyond the JSON contract are allowed."""

    claim_id: str
    domain: Literal["auto"] = "auto"
    evidences: list[Evidence] = Field(default_factory=list)
    fraud: FraudAssessment = Field(default_factory=FraudAssessment)
    consistency: Consistency = Field(default_factory=Consistency)
    agent_status: dict[str, AgentStatus] = Field(default_factory=dict)
    agent_errors: dict[str, list[str]] = Field(default_factory=dict)

    def add(self, evidence: Evidence) -> None:
        if evidence.evidence_id in self.ids():
            raise ValueError(f"duplicate evidence_id {evidence.evidence_id}")
        self.evidences.append(evidence)

    def add_result(self, result: AgentResult) -> None:
        for ev in result.evidences:
            self.add(ev)
        self.agent_status[result.agent] = result.status
        if result.errors:
            self.agent_errors[result.agent] = result.errors

    def ids(self) -> set[str]:
        return {e.evidence_id for e in self.evidences}

    def get(self, evidence_id: str) -> Evidence | None:
        return next((e for e in self.evidences if e.evidence_id == evidence_id), None)

    def by_source(self, source_type: str) -> list[Evidence]:
        return [e for e in self.evidences if e.source_type == source_type]

    def to_contract(self) -> dict[str, Any]:
        """JSON-ready dict that validates against contracts/evidence-store.schema.json."""
        return self.model_dump(mode="json")


# --------------------------------------------------------------------------- output


class Decision(BaseModel):
    """Shape required by RESULTS_EXPECTATIONS.md (+ error_states, letter)."""

    claim_id: str
    decision: Literal["covered", "not_covered", "undetermined"]
    route: Literal["automatic", "human_review", "fraud_review"]
    fraud_score: float = Field(ge=0, le=1)
    fraud_risk: Literal["low", "medium", "high", "unknown"] = "unknown"
    fraud_signals: list[str] = Field(default_factory=list)
    eligible_amount_eur: float | None = None
    citations: list[str] = Field(default_factory=list)  # ev-... ids and C-xx clause ids
    confidence: float = Field(ge=0, le=1)
    needs_human_review: bool
    error_states: list[ErrorState] = Field(default_factory=list)
    explanation: str
    letter: str | None = None
