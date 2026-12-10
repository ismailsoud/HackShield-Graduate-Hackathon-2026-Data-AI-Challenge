"""Blind arbiter: EvidenceStore -> Decision. Never touches raw claim files.

Decision order (docs/ADR.md, ADR-001):
  1 intake  2 eligibility (period, exclusion, coverage)  3 evidence sufficiency (C-03)
  4 consistency / fraud (C-04)  5 ambiguity  6 covered (C-01 + C-05)
"""

from __future__ import annotations

from vericlaim.facts import Facts, read_facts
from vericlaim.schemas import AgentStatus, Decision, ErrorState, EvidenceStore

MIN_KEY_CONFIDENCE = 0.6


def _states(store: EvidenceStore) -> list[ErrorState]:
    out: list[ErrorState] = []
    for st in store.agent_status.values():
        if st is AgentStatus.INVALID_INPUT and ErrorState.INVALID_INPUT not in out:
            out.append(ErrorState.INVALID_INPUT)
        elif st is AgentStatus.LOW_QUALITY and ErrorState.LOW_QUALITY not in out:
            out.append(ErrorState.LOW_QUALITY)
        elif st in (AgentStatus.EXTRACTION_FAILED, AgentStatus.ERROR) and ErrorState.EXTRACTION_FAILED not in out:
            out.append(ErrorState.EXTRACTION_FAILED)
    return out


class _Builder:
    def __init__(self, f: Facts):
        self.f = f
        self.citations: list[str] = []

    def ev(self, *ids: str | None) -> "_Builder":
        for i in ids:
            if i and i not in self.citations and self.f.store.get(i):
                self.citations.append(i)
        return self

    def clause(self, *cids: str) -> "_Builder":
        for cid in cids:
            ev_id = f"ev-contract-{cid.lower()}"
            if self.f.store.get(ev_id) and ev_id not in self.citations:
                self.citations.append(ev_id)
            if cid not in self.citations:
                self.citations.append(cid)  # validator rejects it if retrieval did not surface it
        return self


def arbitrate(store: EvidenceStore) -> Decision:
    f = read_facts(store)
    states = _states(store)
    fraud = store.fraud
    b = _Builder(f)

    def decide(decision: str, route: str, explanation: str, confidence: float, amount: float | None = None, risk: str | None = None) -> Decision:
        st = list(states)
        if route != "automatic" and ErrorState.NEEDS_HUMAN_REVIEW not in st:
            st.append(ErrorState.NEEDS_HUMAN_REVIEW)
        return Decision(
            claim_id=store.claim_id,
            decision=decision,
            route=route,
            fraud_score=fraud.score,
            fraud_risk=risk or fraud.risk,
            fraud_signals=fraud.signals,
            eligible_amount_eur=amount,
            citations=b.citations,
            confidence=round(confidence, 2),
            needs_human_review=route != "automatic",
            error_states=st,
            explanation=explanation,
        )

    # 1. intake -----------------------------------------------------------------------
    if f.intake is not None and not f.intake.attributes.get("valid", True):
        b.ev("ev-intake-validation")
        errs = "; ".join(f.intake.attributes.get("errors", []))
        return decide("undetermined", "human_review", f"Dossier entrant invalide ({errs}). Transmis en revue humaine [ev-intake-validation].", 0.3, risk="unknown")

    # 2. eligibility ------------------------------------------------------------------
    if f.period is not None and f.period.attributes.get("incident_in_period") is False:
        b.ev("ev-form-incident-date", "ev-policy-period").clause("C-01")
        p = f.period.attributes
        return decide(
            "not_covered",
            "automatic",
            f"Le sinistre du {f.incident_date} est hors de la periode de validite de la police "
            f"({p.get('effective_from')} au {p.get('effective_to')}) [ev-form-incident-date, ev-policy-period]. "
            "La clause C-01 exige que le sinistre survienne entre ces dates [C-01].",
            0.95,
            risk="low",
        )
    app = f.applicability.attributes if f.applicability else {}
    if app.get("exclusion_clause"):
        cid = app["exclusion_clause"]
        b.ev("ev-form-incident-type", "ev-policy-coverage", "ev-contract-applicability").clause(cid)
        return decide(
            "not_covered",
            "automatic",
            f"Le sinistre declare est de type '{f.incident_type}' [ev-form-incident-type], exclu par la clause {cid} "
            f"[{cid}]. La garantie demandee n'est donc pas due [ev-contract-applicability].",
            0.93,
            risk="low",
        )
    if app and app.get("coverage_present") is False:
        b.ev("ev-form-incident-type", "ev-policy-coverage", "ev-contract-applicability").clause("C-01")
        return decide(
            "not_covered",
            "automatic",
            f"La police ne comprend pas la garantie '{app.get('required_coverage')}' requise pour un sinistre "
            f"'{f.incident_type}' [ev-policy-coverage, ev-contract-applicability] (C-01) [C-01].",
            0.85,
            risk="low",
        )

    # 3. evidence sufficiency (C-03) --------------------------------------------------
    missing = []
    if not f.description.strip():
        missing.append("description du sinistre")
    if not f.damaged_images:
        missing.append("photo montrant le dommage" if f.images else "photo du dommage")
    if f.doc_amount is None:
        missing.append("devis de reparation lisible")
    if missing:
        b.ev("ev-form-attachments", *[e.evidence_id for e in f.images], "ev-form-description").clause("C-03")
        return decide(
            "undetermined",
            "human_review",
            f"Preuves insuffisantes: {', '.join(missing)} [ev-form-attachments]. Selon la clause C-03, une preuve "
            "manquante ne prouve pas une fraude mais impose une revue humaine [C-03].",
            0.7,
            risk="unknown",
        )

    # 4. consistency / fraud (C-04) ---------------------------------------------------
    if fraud.risk == "high" or store.consistency.status == "inconsistent":
        sig_ids = [i for s in fraud.details for i in s.evidence_ids]
        b.ev(*sig_ids).clause("C-04", "C-01")
        return decide(
            "undetermined",
            "fraud_review",
            f"Contradictions materielles detectees (score de risque {fraud.score:.2f}): "
            + "; ".join(f"{s.description} [{', '.join(s.evidence_ids)}]" for s in fraud.details)
            + ". La clause C-04 impose une revue fraude; un signal n'est pas une preuve de fraude [C-04]. "
            "La couverture C-01 ne peut etre confirmee tant que la coherence n'est pas etablie [C-01].",
            0.75,
        )

    # 5. ambiguity --------------------------------------------------------------------
    key = [f.doc_amount, *f.damaged_images]
    low_conf = [e.evidence_id for e in key if e and e.confidence < MIN_KEY_CONFIDENCE]
    if fraud.risk == "medium" or store.consistency.status == "ambiguous" or low_conf or states:
        reasons = []
        if fraud.risk == "medium":
            reasons.append(f"risque moyen ({fraud.score:.2f})")
        if store.consistency.status == "ambiguous":
            reasons.append("incoherences mineures: " + "; ".join(store.consistency.issues))
        if low_conf:
            reasons.append("confiance insuffisante: " + ", ".join(low_conf))
        if states:
            reasons.append("etat degrade: " + ", ".join(s.value for s in states))
        b.ev(*[i for s in fraud.details for i in s.evidence_ids], *low_conf, "ev-pdf-estimate-amount").clause("C-01")
        return decide("undetermined", "human_review", "Dossier ambigu (" + " | ".join(reasons) + "). Revue humaine requise avant application de C-01 [C-01].", 0.55)

    # 6. covered ----------------------------------------------------------------------
    doc_amt = f.doc_amount.attributes["amount_eur"]
    use_declared = bool(f.declared_amount) and f.declared_amount < doc_amt
    base = f.declared_amount if use_declared else doc_amt
    ded = f.deductible.attributes.get("deductible_eur", 0) if f.deductible else 0
    eligible = max(base - ded, 0)
    b.ev("ev-form-incident-date", "ev-policy-period", *[e.evidence_id for e in f.damaged_images], "ev-pdf-estimate-amount")
    if use_declared:
        b.ev("ev-form-declared-amount")
    b.ev("ev-policy-deductible")
    b.clause("C-01", "C-05")
    img_ids = ", ".join(e.evidence_id for e in f.damaged_images)
    conf = min([f.doc_amount.confidence, *[e.confidence for e in f.damaged_images]])
    base_txt = (
        f"montant declare {base:g} EUR [ev-form-declared-amount] (inferieur au devis {doc_amt:g} EUR [ev-pdf-estimate-amount])"
        if use_declared
        else f"devis {doc_amt:g} EUR [ev-pdf-estimate-amount]"
    )
    info = [s for s in fraud.details]
    info_txt = (" Signaux faibles notes pour information: " + "; ".join(f"{s.description} [{', '.join(s.evidence_ids)}]" for s in info) + ".") if info else ""
    if info:
        b.ev(*[i for s in info for i in s.evidence_ids])
    return decide(
        "covered",
        "automatic",
        f"Sinistre '{f.incident_type}' du {f.incident_date} survenu pendant la periode de validite [ev-form-incident-date, ev-policy-period], "
        f"dommage constate [{img_ids}] et coherent avec la declaration: couvert selon C-01 [C-01]. "
        f"Montant eligible = {base_txt} moins franchise {ded:g} EUR [ev-policy-deductible] "
        f"= {eligible:g} EUR (C-05) [C-05].{info_txt}",
        conf,
        amount=eligible,
    )
