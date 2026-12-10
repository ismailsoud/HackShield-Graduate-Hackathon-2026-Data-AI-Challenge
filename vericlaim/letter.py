"""Draft letter from the decision only (template; never sent automatically)."""

from __future__ import annotations

from vericlaim.schemas import Decision

HEADER = "VeriClaim Mutual (assureur fictif) - PROJET DE LETTRE, a valider par un gestionnaire\n"


def draft(decision: Decision) -> str:
    refs = ", ".join(decision.citations)
    if decision.decision == "covered":
        body = (
            f"Nous avons le plaisir de vous informer que votre sinistre {decision.claim_id} est pris en charge. "
            f"Le montant eligible est de {decision.eligible_amount_eur:g} EUR, franchise deduite."
        )
    elif decision.decision == "not_covered":
        body = f"Apres examen, votre sinistre {decision.claim_id} n'entre pas dans les garanties de votre contrat."
    elif decision.route == "fraud_review":
        body = (
            f"Votre dossier {decision.claim_id} necessite des verifications complementaires avant toute decision. "
            "Un gestionnaire vous contactera. Cette etape est habituelle et ne constitue pas une mise en cause."
        )
    else:
        body = (
            f"Votre dossier {decision.claim_id} est en cours d'examen par un gestionnaire. "
            "Des pieces complementaires pourront vous etre demandees."
        )
    return f"{HEADER}\nMadame, Monsieur,\n\n{body}\n\nMotif: {decision.explanation}\n\nReferences: {refs}\n\nCordialement,\nService sinistres"
