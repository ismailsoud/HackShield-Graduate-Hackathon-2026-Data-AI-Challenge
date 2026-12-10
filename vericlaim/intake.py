"""Intake validation: the first deterministic gate (state `invalid_input`)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from vericlaim.schemas import Claim, Evidence, Policy

COVERAGE_ALIASES = {
    "dommages collision": "collision_damage",
    "collision": "collision_damage",
    "vol": "theft",
    "bris de glace": "glass",
    "responsabilite civile": "third_party_liability",
}


@dataclass
class IntakeReport:
    claim: Claim | None
    policy: Policy | None
    errors: list[str] = field(default_factory=list)  # blocking -> invalid_input
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.claim is not None and not self.errors

    def evidence(self, claim_id: str | None = None) -> Evidence:
        cid = claim_id or (self.claim.claim_id if self.claim else "unknown")
        status = "valide" if self.ok else "invalide"
        return Evidence(
            evidence_id="ev-intake-validation",
            source_type="form",
            source_ref=f"intake#{cid}",
            claim=f"Le dossier entrant est {status}."
            + (f" Erreurs: {'; '.join(self.errors)}." if self.errors else "")
            + (f" Avertissements: {'; '.join(self.warnings)}." if self.warnings else ""),
            confidence=1.0,
            attributes={"valid": self.ok, "errors": self.errors, "warnings": self.warnings},
        )


def normalise_policy(policy: Policy) -> Policy:
    cov = [COVERAGE_ALIASES.get(c.strip().lower(), c.strip().lower()) for c in policy.coverage]
    return policy.model_copy(update={"coverage": cov})


def validate(raw: dict[str, Any] | Claim, base_dir: Path | None, policies: dict[str, Policy]) -> IntakeReport:
    """Validate one raw claim dict. Never raises."""
    if isinstance(raw, Claim):
        claim = raw
    else:
        if not isinstance(raw, dict):
            return IntakeReport(None, None, ["claim is not a JSON object"])
        if "_parse_error" in raw:
            return IntakeReport(None, None, [raw["_parse_error"]])
        try:
            claim = Claim.model_validate({**raw, "base_dir": base_dir})
        except ValidationError as exc:
            errs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
            return IntakeReport(None, None, errs)

    errors: list[str] = []
    warnings: list[str] = []

    policy = policies.get(claim.policy_id or "") or claim.policy
    if policy is None:
        errors.append(f"unknown policy '{claim.policy_id}'")
    else:
        policy = normalise_policy(policy)

    if not claim.incident.description.strip():
        warnings.append("empty incident description")
    if not claim.attachments:
        warnings.append("no attachment")
    for att in claim.attachments:
        if att.type == "unknown":
            errors.append(f"unsupported file type: {att.path}")
        elif not claim.resolve(att).exists():
            errors.append(f"attachment not found: {att.path}")
        elif att.type == "audio":
            warnings.append(f"audio not processed in this prototype: {att.path}")

    return IntakeReport(claim, policy, errors, warnings)


def load_raw(path: str | Path) -> tuple[list[Any], str | None]:
    """Read a claim file. Returns (items, parse_error)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], f"cannot parse claim file: {type(exc).__name__}: {exc}"
    return (raw if isinstance(raw, list) else [raw]), None
