"""Deterministic coordinator (code, not an LLM).

intake -> [form | document | image | contract] in parallel -> fraud/consistency
-> blind arbiter -> citation validator -> (optional LLM wording) -> letter.
Every failure becomes an explicit state; the graph always reaches a Decision.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vericlaim import CONTRACT_MD, REPO_ROOT, intake, letter, llm
from vericlaim.agents.base import RunContext
from vericlaim.agents.contract_agent import ContractAgent
from vericlaim.agents.document_agent import DocumentAgent
from vericlaim.agents.form_agent import FormAgent
from vericlaim.agents.fraud_agent import assess
from vericlaim.agents.image_agent import ImageAgent
from vericlaim.arbiter import arbitrate
from vericlaim.citations import validate
from vericlaim.rag import parse_contract
from vericlaim.schemas import AgentStatus, Decision, ErrorState, EvidenceStore, Policy, load_policies


@dataclass
class RunResult:
    decision: Decision
    store: EvidenceStore
    trace: list[dict[str, Any]] = field(default_factory=list)
    citation_errors: list[str] = field(default_factory=list)
    latency_ms: float = 0.0


class Pipeline:
    def __init__(self, contract_path: Path = CONTRACT_MD, llm_fn: llm.LLMFn | None = None, vision_backend: str | None = None):
        self.contract_ids = {c.clause_id for c in parse_contract(contract_path)}
        self.agents = [FormAgent(), DocumentAgent(), ImageAgent(vision_backend), ContractAgent(contract_path)]
        self.llm_fn = llm_fn
        self.pool = ThreadPoolExecutor(max_workers=len(self.agents))

    def run(self, raw: dict[str, Any], base_dir: Path | None, policies: dict[str, Policy]) -> RunResult:
        t0 = time.perf_counter()
        trace: list[dict[str, Any]] = []

        def log(step: str, status: str, ms: float, **kw: Any) -> None:
            trace.append({"step": step, "status": status, "latency_ms": round(ms, 2), **kw})

        # 1. intake
        t = time.perf_counter()
        report = intake.validate(raw, base_dir, policies)
        claim_id = report.claim.claim_id if report.claim else str(raw.get("claim_id", "unknown") if isinstance(raw, dict) else "unknown")
        store = EvidenceStore(claim_id=claim_id)
        store.add(report.evidence(claim_id))
        store.agent_status["intake"] = AgentStatus.OK if report.ok else AgentStatus.INVALID_INPUT
        if report.errors:
            store.agent_errors["intake"] = report.errors
        log("intake", store.agent_status["intake"].value, (time.perf_counter() - t) * 1000, errors=report.errors)

        # 2. specialists in parallel (only if the claim object could be built)
        if report.claim is not None:
            ctx = RunContext(policy=report.policy)
            futures = {a.name: self.pool.submit(a, report.claim, ctx) for a in self.agents}
            for name, fut in futures.items():
                res = fut.result()
                try:
                    store.add_result(res)
                except ValueError as exc:  # duplicate ids = invalid specialist output, rejected explicitly
                    store.agent_status[name] = AgentStatus.ERROR
                    store.agent_errors[name] = [str(exc)]
                log(name, store.agent_status[name].value, res.latency_ms, n_evidence=len(res.evidences), errors=res.errors)

        # 3. fraud + consistency (EvidenceStore only)
        t = time.perf_counter()
        store.fraud, store.consistency = assess(store)
        log("fraud", store.fraud.risk, (time.perf_counter() - t) * 1000, score=store.fraud.score)

        # 4. blind arbiter + citation validation
        t = time.perf_counter()
        decision = arbitrate(store.model_copy(deep=True))
        rep = validate(decision, store, self.contract_ids)
        log("arbiter", decision.route, (time.perf_counter() - t) * 1000, decision=decision.decision)
        if not rep.valid:
            decision = decision.model_copy(
                update={
                    "route": "human_review",
                    "decision": "undetermined",
                    "needs_human_review": True,
                    "eligible_amount_eur": None,
                    "error_states": sorted(set(decision.error_states) | {ErrorState.CITATION_INVALID, ErrorState.NEEDS_HUMAN_REVIEW}, key=lambda s: s.value),
                    "explanation": decision.explanation + " | Sortie rejetee par le validateur de citations: " + "; ".join(rep.errors),
                }
            )
        log("citations", "valid" if rep.valid else "citation_invalid", 0, errors=rep.errors)

        # 5. optional LLM wording (validated again inside)
        if rep.valid and (self.llm_fn is not None or llm.enabled()):
            decision, outcome = llm.rewrite(decision, store, self.contract_ids, fn=self.llm_fn)
            log("llm", "used" if outcome.used else "fallback_template", outcome.latency_ms, attempts=outcome.attempts, rejected=outcome.rejected, tokens=outcome.tokens, error=outcome.error)

        decision = decision.model_copy(update={"letter": letter.draft(decision)})
        total = (time.perf_counter() - t0) * 1000
        return RunResult(decision, store, trace, rep.errors, round(total, 2))


def run_file(path: str | Path, claim_id: str | None = None, policies_path: str | Path | None = None, pipeline: Pipeline | None = None) -> list[RunResult]:
    path = Path(path)
    items, err = intake.load_raw(path)
    pipeline = pipeline or Pipeline()
    pol_path = Path(policies_path) if policies_path else path.parent / "policies.json"
    policies = load_policies(pol_path) if pol_path.exists() else {}
    if err:
        return [pipeline.run({"claim_id": path.stem, "_parse_error": err}, path.parent, policies)]
    if claim_id:
        items = [i for i in items if isinstance(i, dict) and i.get("claim_id") == claim_id]
    return [pipeline.run(i, path.parent.resolve(), policies) for i in items]


def save(result: RunResult, out_dir: str | Path = REPO_ROOT / "results" / "runs") -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cid = result.decision.claim_id
    (out / f"{cid}.decision.json").write_text(result.decision.model_dump_json(indent=2), encoding="utf-8")
    (out / f"{cid}.evidence-store.json").write_text(json.dumps(result.store.to_contract(), indent=2, ensure_ascii=False), encoding="utf-8")
    (out / f"{cid}.trace.jsonl").write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in result.trace), encoding="utf-8")
    return out
