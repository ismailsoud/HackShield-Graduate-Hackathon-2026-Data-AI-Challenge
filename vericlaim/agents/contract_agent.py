"""Contract reasoner: policy facts + retrieved clauses -> ev-policy-* / ev-contract-* evidences.

Retrieval decides WHICH clauses are relevant; only retrieved clauses enter the
EvidenceStore, so the arbiter can only cite clauses that retrieval surfaced.
"""

from __future__ import annotations

import re

from vericlaim import CONTRACT_MD
from vericlaim.agents.base import Agent, RunContext
from vericlaim.rag import Clause, Retriever, parse_contract
from vericlaim.schemas import AgentResult, AgentStatus, Claim, Evidence
from vericlaim.textutils import norm

# incident type -> coverage key it needs
REQUIRED_COVERAGE = {
    "collision": "collision_damage",
    "theft": "theft",
    "glass": "glass",
    "glass_breakage": "glass",
    "liability": "third_party_liability",
}


def excluded_subject(c: Clause) -> str:
    """What an exclusion clause excludes: its title + the sentence subject before
    'without' / 'is excluded' (negation matters: 'failure WITHOUT an insured collision'
    excludes the failure, not the collision)."""
    subject = re.split(r"\bwithout\b|\bsans\b|\bis excluded\b|\best exclu", norm(c.text))[0]
    return norm(c.title) + " | " + subject


def clause_evidence(c: Clause, score: float, query: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev-contract-{c.slug}",
        source_type="contract",
        source_ref=f"auto-policy-synthetic.md#{c.clause_id}",
        claim=f"Clause {c.clause_id} - {c.title}: {c.text}",
        confidence=1.0,
        attributes={"clause_id": c.clause_id, "kind": c.kind, "title": c.title, "retrieval_score": round(score, 4), "query": query},
    )


class ContractAgent(Agent):
    name = "contract"

    def __init__(self, contract_path=CONTRACT_MD, retriever: Retriever | None = None):
        self.clauses = parse_contract(contract_path)
        self.retriever = retriever or Retriever(self.clauses)

    def _run(self, claim: Claim, ctx: RunContext) -> AgentResult:
        policy = ctx.policy
        if policy is None:
            return AgentResult(agent=self.name, status=AgentStatus.INVALID_INPUT, errors=["no policy"])
        ev: list[Evidence] = []
        inc_type = claim.incident.type
        period = f"{policy.effective_from or '?'} -> {policy.effective_to or '?'}"
        ev += [
            Evidence(
                evidence_id="ev-policy-coverage",
                source_type="contract",
                source_ref=f"policies.json#{policy.policy_id}/coverage",
                claim=f"La police {policy.policy_id} couvre: {', '.join(policy.coverage) or 'aucune garantie'}.",
                confidence=1.0,
                attributes={"policy_id": policy.policy_id, "coverage": policy.coverage, "product": policy.product},
            ),
            Evidence(
                evidence_id="ev-policy-period",
                source_type="contract",
                source_ref=f"policies.json#{policy.policy_id}/effective",
                claim=f"La police {policy.policy_id} est en vigueur du {period.replace(' -> ', ' au ')}.",
                confidence=1.0,
                attributes={
                    "effective_from": policy.effective_from.isoformat() if policy.effective_from else None,
                    "effective_to": policy.effective_to.isoformat() if policy.effective_to else None,
                    "incident_in_period": policy.is_active_on(claim.incident.date),
                },
            ),
            Evidence(
                evidence_id="ev-policy-deductible",
                source_type="contract",
                source_ref=f"policies.json#{policy.policy_id}/deductible_eur",
                claim=f"La franchise de la police {policy.policy_id} est de {policy.deductible_eur:g} EUR.",
                confidence=1.0,
                attributes={"deductible_eur": policy.deductible_eur},
            ),
        ]

        # --- retrieval: one query per question the arbiter has to answer
        readable = inc_type.replace("_", " ")
        queries = {
            "coverage": f"{readable} damage covered between policy effective dates",
            "exclusion": f"{readable} excluded from coverage",
            "evidence": "missing evidence of the damage requires human review",
            "fraud": "contradictions between declared date damage description repair estimate fraud review",
            "deductible": "deductible subtracted from eligible repair amount covered claim",
        }
        retrieved: dict[str, tuple[Clause, float, str]] = {}
        for _purpose, q in queries.items():
            for clause, score in self.retriever.search(q, k=1):
                if clause.clause_id not in retrieved or retrieved[clause.clause_id][1] < score:
                    retrieved[clause.clause_id] = (clause, score, q)
        for clause, score, q in sorted(retrieved.values(), key=lambda x: x[0].clause_id):
            ev.append(clause_evidence(clause, score, q))

        # --- applicability: does a retrieved exclusion clause name this incident type?
        exclusion = next(
            (c for c, _, _ in retrieved.values() if c.kind == "exclusion" and norm(readable) in excluded_subject(c)),
            None,
        )
        required = REQUIRED_COVERAGE.get(inc_type)
        covered_type = required is not None and required in policy.coverage
        ev.append(
            Evidence(
                evidence_id="ev-contract-applicability",
                source_type="contract",
                source_ref=f"policies.json#{policy.policy_id} + auto-policy-synthetic.md",
                claim=(
                    f"Le type '{inc_type}' est exclu par la clause {exclusion.clause_id}."
                    if exclusion
                    else f"Le type '{inc_type}' requiert la garantie '{required}', "
                    + ("presente" if covered_type else "absente")
                    + f" dans la police {policy.policy_id}."
                ),
                confidence=0.95,
                attributes={
                    "incident_type": inc_type,
                    "required_coverage": required,
                    "coverage_present": covered_type,
                    "exclusion_clause": exclusion.clause_id if exclusion else None,
                },
            )
        )
        return AgentResult(agent=self.name, evidences=ev)
