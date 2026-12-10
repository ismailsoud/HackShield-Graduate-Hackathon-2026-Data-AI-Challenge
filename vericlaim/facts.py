"""Typed view over an EvidenceStore (used by the fraud auditor and the arbiter).

Reads ONLY the EvidenceStore - never claim files or attachments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from vericlaim.schemas import AgentStatus, Evidence, EvidenceStore


def _d(v: str | None) -> date | None:
    return date.fromisoformat(v) if v else None


@dataclass
class Facts:
    store: EvidenceStore
    incident_date: date | None = None
    incident_type: str | None = None
    declared_amount: float | None = None
    declared_at: date | None = None
    description: str = ""
    desc_zones: set[str] = field(default_factory=set)
    desc_severity: str | None = None
    attachment_counts: dict = field(default_factory=dict)
    images: list[Evidence] = field(default_factory=list)
    doc_amount: Evidence | None = None
    doc_date: Evidence | None = None
    doc_zone: Evidence | None = None
    coverage: Evidence | None = None
    period: Evidence | None = None
    deductible: Evidence | None = None
    applicability: Evidence | None = None
    clauses: dict[str, Evidence] = field(default_factory=dict)  # "C-01" -> evidence
    intake: Evidence | None = None

    @property
    def damaged_images(self) -> list[Evidence]:
        return [e for e in self.images if e.attributes.get("damage_present")]

    def status(self, agent: str) -> AgentStatus | None:
        return self.store.agent_status.get(agent)


def read_facts(store: EvidenceStore) -> Facts:
    f = Facts(store=store)
    get = store.get
    if e := get("ev-form-incident-date"):
        f.incident_date = _d(e.attributes.get("incident_date"))
    if e := get("ev-form-incident-type"):
        f.incident_type = e.attributes.get("incident_type")
    if e := get("ev-form-declared-amount"):
        f.declared_amount = e.attributes.get("amount_eur")
    if e := get("ev-form-declared-at"):
        f.declared_at = _d(e.attributes.get("declared_at"))
    if e := get("ev-form-description"):
        f.description = e.attributes.get("description", "")
        f.desc_zones = set(e.attributes.get("zones", []))
        f.desc_severity = e.attributes.get("severity")
    if e := get("ev-form-attachments"):
        f.attachment_counts = e.attributes.get("counts", {})
    f.images = store.by_source("image")
    f.doc_amount = get("ev-pdf-estimate-amount")
    f.doc_date = get("ev-pdf-estimate-date")
    f.doc_zone = get("ev-pdf-estimate-zone")
    f.coverage = get("ev-policy-coverage")
    f.period = get("ev-policy-period")
    f.deductible = get("ev-policy-deductible")
    f.applicability = get("ev-contract-applicability")
    f.intake = get("ev-intake-validation")
    for e in store.by_source("contract"):
        cid = e.attributes.get("clause_id")
        if cid:
            f.clauses[cid] = e
    return f
