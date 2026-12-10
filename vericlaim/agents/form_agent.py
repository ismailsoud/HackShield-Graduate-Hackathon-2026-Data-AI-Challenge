"""Form specialist: structured claim fields -> ev-form-* evidences."""

from __future__ import annotations

from vericlaim.agents.base import Agent, RunContext
from vericlaim.schemas import AgentResult, Claim, Evidence
from vericlaim.textutils import severity_in, zones_in


class FormAgent(Agent):
    name = "form"

    def _run(self, claim: Claim, ctx: RunContext) -> AgentResult:
        ev: list[Evidence] = []
        inc = claim.incident
        ev.append(
            Evidence(
                evidence_id="ev-form-incident-date",
                source_type="form",
                source_ref="claim.json#/incident/date",
                claim=f"La date du sinistre declaree est le {inc.date.isoformat()}.",
                confidence=1.0,
                attributes={"incident_date": inc.date.isoformat()},
            )
        )
        ev.append(
            Evidence(
                evidence_id="ev-form-incident-type",
                source_type="form",
                source_ref="claim.json#/incident/type",
                claim=f"Le type de sinistre declare est '{inc.type}'.",
                confidence=1.0,
                attributes={"incident_type": inc.type},
            )
        )
        zones = sorted(zones_in(inc.description))
        ev.append(
            Evidence(
                evidence_id="ev-form-description",
                source_type="form",
                source_ref="claim.json#/incident/description",
                claim=f"Description declaree: \"{inc.description}\".",
                confidence=1.0 if inc.description.strip() else 0.0,
                attributes={
                    "description": inc.description,
                    "zones": zones,
                    "severity": severity_in(inc.description),
                    "has_description": bool(inc.description.strip()),
                },
            )
        )
        if claim.estimated_amount_eur is not None:
            ev.append(
                Evidence(
                    evidence_id="ev-form-declared-amount",
                    source_type="form",
                    source_ref="claim.json#/estimated_amount_eur",
                    claim=f"Le montant declare par l'assure est de {claim.estimated_amount_eur:g} EUR.",
                    confidence=1.0,
                    attributes={"amount_eur": claim.estimated_amount_eur},
                )
            )
        if claim.declared_at is not None:
            ev.append(
                Evidence(
                    evidence_id="ev-form-declared-at",
                    source_type="form",
                    source_ref="claim.json#/declared_at",
                    claim=f"Le sinistre a ete declare le {claim.declared_at.date().isoformat()}.",
                    confidence=1.0,
                    attributes={"declared_at": claim.declared_at.date().isoformat()},
                )
            )
        counts = {t: sum(1 for a in claim.attachments if a.type == t) for t in ("image", "pdf", "audio", "unknown")}
        ev.append(
            Evidence(
                evidence_id="ev-form-attachments",
                source_type="form",
                source_ref="claim.json#/attachments",
                claim=f"Pieces jointes fournies: {counts['image']} image(s), {counts['pdf']} document(s).",
                confidence=1.0,
                attributes={"counts": counts, "paths": [a.path for a in claim.attachments]},
            )
        )
        return AgentResult(agent=self.name, evidences=ev)
