"""Citation validator (3 levels). Any failure -> state `citation_invalid` -> human review.

1. existence : every cited id exists (ev-* in the EvidenceStore; C-xx in the contract
               AND surfaced by retrieval, i.e. its ev-contract-c-xx is in the store).
2. support   : every EUR amount / ISO date written in the explanation is backed by a
               cited evidence attribute (or derivable: amount - deductible); every
               [bracketed] id in the explanation is in the citation list.
3. relevance : cited clauses fit the decision (exclusion for not_covered via exclusion,
               C-03 for missing evidence, C-04 for fraud review, C-05 when covered).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from vericlaim.schemas import Decision, EvidenceStore

CLAUSE = re.compile(r"^C-\d{2}$")
BRACKET = re.compile(r"\[([^\]]+)\]")
EUR = re.compile(r"(\d+(?:[.,]\d+)?)\s*EUR")
ISO = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")


@dataclass
class CitationReport:
    valid: bool = True
    errors: list[str] = field(default_factory=list)
    checked: int = 0

    def fail(self, level: int, msg: str) -> None:
        self.valid = False
        self.errors.append(f"L{level}: {msg}")


def _numbers(v, out: set[float]) -> None:
    if isinstance(v, bool):
        return
    if isinstance(v, (int, float)):
        out.add(round(float(v), 2))
    elif isinstance(v, dict):
        for x in v.values():
            _numbers(x, out)
    elif isinstance(v, list):
        for x in v:
            _numbers(x, out)


def _strings(v, out: list[str]) -> None:
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, dict):
        for x in v.values():
            _strings(x, out)
    elif isinstance(v, list):
        for x in v:
            _strings(x, out)


def validate(decision: Decision, store: EvidenceStore, contract_ids: set[str]) -> CitationReport:
    r = CitationReport()
    cited = list(decision.citations)
    r.checked = len(cited)
    if not cited:
        r.fail(1, "decision has no citation")

    # level 1 - existence
    ids = store.ids()
    for c in cited:
        if CLAUSE.match(c):
            if c not in contract_ids:
                r.fail(1, f"clause {c} does not exist in the contract")
            elif f"ev-contract-{c.lower()}" not in ids:
                r.fail(1, f"clause {c} was not retrieved for this claim")
        elif c not in ids:
            r.fail(1, f"evidence {c} not in EvidenceStore")

    # level 2 - support
    for group in BRACKET.findall(decision.explanation):
        for tok in (t.strip() for t in group.split(",")):
            if (tok.startswith("ev-") or CLAUSE.match(tok)) and tok not in cited:
                r.fail(2, f"explanation references {tok} but it is not cited")
    referenced = {t.strip() for g in BRACKET.findall(decision.explanation) for t in g.split(",")}
    for c in cited:
        if CLAUSE.match(c) and c not in referenced:
            r.fail(2, f"clause {c} is cited but not referenced in the explanation")
    nums: set[float] = set()
    texts: list[str] = []
    cited_ev = [store.get(c) for c in cited if not CLAUSE.match(c)]
    for e in cited_ev:
        if e:
            _numbers(e.attributes, nums)
            _strings(e.attributes, texts)
            texts.append(e.claim)
    derivable = set(nums) | {round(a - b, 2) for a in nums for b in nums} | {round(max(a - b, 0), 2) for a in nums for b in nums}
    if decision.eligible_amount_eur is not None and round(decision.eligible_amount_eur, 2) not in derivable:
        r.fail(2, f"eligible amount {decision.eligible_amount_eur} not derivable from cited evidence")
    for raw in EUR.findall(decision.explanation):
        val = round(float(raw.replace(",", ".")), 2)
        if val not in derivable:
            r.fail(2, f"amount {raw} EUR in explanation not supported by cited evidence")
    joined = " ".join(texts)
    for d in ISO.findall(decision.explanation):
        if d not in joined:
            r.fail(2, f"date {d} in explanation not supported by cited evidence")

    # level 3 - relevance
    clauses = {c for c in cited if CLAUSE.match(c)}
    kinds = {store.get(f"ev-contract-{c.lower()}").attributes.get("kind") for c in clauses if store.get(f"ev-contract-{c.lower()}")}
    if decision.decision == "covered":
        if "coverage" not in kinds:
            r.fail(3, "covered decision without a coverage clause")
        if decision.eligible_amount_eur is not None and "deductible" not in kinds:
            r.fail(3, "amount computed without citing the deductible clause")
    if decision.decision == "not_covered" and not ({"exclusion", "coverage"} & kinds):
        r.fail(3, "not_covered decision without exclusion or coverage clause")
    if decision.route == "fraud_review" and "fraud" not in kinds:
        r.fail(3, "fraud review without the fraud-review clause")
    return r
