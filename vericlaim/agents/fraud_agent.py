"""Consistency auditor + fraud aggregator. Input: EvidenceStore only.

Score = noisy-OR of explainable signal weights: 1 - prod(1 - w_i).
Each signal cites the evidence ids it is based on. A high score never means
"fraud": it routes the claim to a human fraud review (contract clause C-04).
Weights/thresholds: tuned on the dev split only (docs/ADR.md, ADR-004).
"""

from __future__ import annotations

from vericlaim.facts import Facts, read_facts
from vericlaim.schemas import Consistency, EvidenceStore, FraudAssessment, FraudSignal
from vericlaim.textutils import SEVERITY_RANK, zones_compatible

WEIGHTS = {
    "estimate_before_incident": 0.45,
    "amount_mismatch_major": 0.45,  # declared / estimate ratio >= 3 (or <= 1/3)
    "amount_mismatch": 0.25,  # ratio >= 1.5
    "zone_mismatch": 0.30,
    "severity_mismatch": 0.30,  # dev-tuned (ADR-004): C-04 lists description vs damage
    "late_declaration": 0.10,
    "incident_near_policy_start": 0.10,
}
HIGH = 0.5  # >= HIGH -> fraud_review
MEDIUM = 0.25  # >= MEDIUM -> human review
INFO_ONLY = 0.15  # signals below this weight never block an automatic decision on their own


def detect_signals(f: Facts) -> tuple[list[FraudSignal], list[str]]:
    """Return (fraud signals, consistency issues that are not fraud signals)."""
    sig: list[FraudSignal] = []
    issues: list[str] = []

    def add(code: str, desc: str, ids: list[str], weight: float | None = None) -> None:
        sig.append(FraudSignal(code=code, description=desc, weight=weight if weight is not None else WEIGHTS[code], evidence_ids=ids))

    if f.doc_date and f.incident_date:
        est = f.doc_date.attributes["estimate_date"]
        if est < f.incident_date.isoformat():
            add(
                "estimate_before_incident",
                f"le devis ({est}) est anterieur a la date du sinistre ({f.incident_date})",
                ["ev-pdf-estimate-date", "ev-form-incident-date"],
            )
    if f.doc_amount and f.declared_amount:
        doc = f.doc_amount.attributes["amount_eur"]
        ratio = max(doc, f.declared_amount) / max(min(doc, f.declared_amount), 1)
        ids = ["ev-form-declared-amount", "ev-pdf-estimate-amount"]
        if ratio >= 3:
            add("amount_mismatch_major", f"montant declare {f.declared_amount:g} EUR vs devis {doc:g} EUR (x{ratio:.1f})", ids)
        elif ratio >= 1.5:
            add("amount_mismatch", f"montant declare {f.declared_amount:g} EUR vs devis {doc:g} EUR (x{ratio:.1f})", ids)

    dmg = f.damaged_images
    img_zones = set().union(*(set(e.attributes.get("zones", [])) for e in dmg)) if dmg else set()
    doc_zones = set(f.doc_zone.attributes.get("zones", [])) if f.doc_zone else set()
    pairs = [
        ("description", f.desc_zones, "ev-form-description", "image", img_zones, [e.evidence_id for e in dmg]),
        ("devis", doc_zones, "ev-pdf-estimate-zone", "image", img_zones, [e.evidence_id for e in dmg]),
        ("description", f.desc_zones, "ev-form-description", "devis", doc_zones, ["ev-pdf-estimate-zone"]),
    ]
    for la, za, ida, lb, zb, idb in pairs:
        if za and zb and not zones_compatible(za, zb):
            add("zone_mismatch", f"zone {la} ({', '.join(sorted(za))}) incompatible avec zone {lb} ({', '.join(sorted(zb))})", [ida, *idb])
            break

    if dmg and f.desc_severity:
        img_sev = max((e.attributes.get("severity", "none") for e in dmg), key=lambda s: SEVERITY_RANK.get(s, 0))
        if abs(SEVERITY_RANK.get(f.desc_severity, 0) - SEVERITY_RANK.get(img_sev, 0)) >= 2 or (
            f.desc_severity == "severe" and img_sev in ("minor", "moderate")
        ):
            add(
                "severity_mismatch",
                f"gravite declaree '{f.desc_severity}' vs gravite observee '{img_sev}'",
                ["ev-form-description", *[e.evidence_id for e in dmg]],
            )

    if f.declared_at and f.incident_date and (f.declared_at - f.incident_date).days > 30:
        add("late_declaration", f"declaration {(f.declared_at - f.incident_date).days} jours apres le sinistre", ["ev-form-declared-at", "ev-form-incident-date"])

    if f.period and f.incident_date and f.period.attributes.get("effective_from"):
        from datetime import date

        start = date.fromisoformat(f.period.attributes["effective_from"])
        if 0 <= (f.incident_date - start).days <= 15:
            add("incident_near_policy_start", f"sinistre {(f.incident_date - start).days} jours apres le debut de la police", ["ev-policy-period", "ev-form-incident-date"])

    # non-fraud consistency issues
    if f.images and not dmg:
        issues.append("aucune image ne montre de dommage alors qu'un dommage est declare [" + ", ".join(e.evidence_id for e in f.images) + "]")
    return sig, issues


def assess(store: EvidenceStore) -> tuple[FraudAssessment, Consistency]:
    f = read_facts(store)
    signals, issues = detect_signals(f)
    score = 1.0
    for s in signals:
        score *= 1 - s.weight
    score = round(1 - score, 3)

    app = f.applicability.attributes if f.applicability else {}
    excluded = bool(app.get("exclusion_clause")) or app.get("coverage_present") is False
    out_of_period = f.period is not None and f.period.attributes.get("incident_in_period") is False
    has_doc = f.doc_amount is not None
    has_dmg_image = bool(f.damaged_images)

    if excluded or out_of_period:
        # No indemnity at stake: signals are reported for transparency but not scored.
        fraud = FraudAssessment(
            score=0.0,
            risk="low",
            assessed=False,
            details=signals,
            signals=["info (non note, dossier hors garantie): " + s.as_text() for s in signals],
        )
    elif not (has_doc and has_dmg_image):
        fraud = FraudAssessment(score=score, risk="unknown", assessed=False, details=signals, signals=[s.as_text() for s in signals])
    else:
        risk = "high" if score >= HIGH else "medium" if score >= MEDIUM else "low"
        fraud = FraudAssessment(score=score, risk=risk, assessed=True, details=signals, signals=[s.as_text() for s in signals])

    all_issues = [s.description for s in signals] + issues
    strong = any(s.weight >= 0.3 for s in signals)
    # weak signals (w < INFO_ONLY) alone are informational, not ambiguity (dev-tuned, ADR-004)
    notable = issues or any(s.weight >= INFO_ONLY for s in signals)
    status = "inconsistent" if strong else "ambiguous" if notable else "consistent"
    return fraud, Consistency(status=status, issues=all_issues)
