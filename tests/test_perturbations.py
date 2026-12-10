"""Degraded inputs: every perturbation yields an explicit state and a valid, cited Decision."""

import pytest

from vericlaim import SYNTHETIC_DIR
from vericlaim.bench.perturb import PERTURBATIONS, base_claim
from vericlaim.citations import validate
from vericlaim.orchestrator import run_file
from vericlaim.schemas import Decision, load_policies

POLICIES = load_policies(SYNTHETIC_DIR / "policies.json")
CONTRACT_IDS = {f"C-0{i}" for i in range(1, 6)}


@pytest.mark.parametrize("name", sorted(PERTURBATIONS))
def test_perturbation(pipeline, tmp_path, name):
    fn, route, state = PERTURBATIONS[name]
    claim = fn(base_claim(), tmp_path)
    res = pipeline.run(claim, tmp_path, POLICIES)
    d = res.decision
    assert isinstance(d, Decision)
    assert d.route == route, d.explanation
    assert d.needs_human_review
    if state:
        assert state in [s.value for s in d.error_states]
    assert d.citations, "even degraded decisions must cite their evidence"
    assert validate(d, res.store, CONTRACT_IDS).valid


def test_malformed_json_file(pipeline, tmp_path):
    bad = tmp_path / "claims.json"
    bad.write_text('{"claim_id": "CLM-BROKEN", "incident": ', encoding="utf-8")
    (res,) = run_file(bad, pipeline=pipeline)
    assert res.decision.route == "human_review"
    assert "invalid_input" in [s.value for s in res.decision.error_states]
    assert "ev-intake-validation" in res.decision.citations


def test_agent_crash_still_yields_decision(pipeline, tmp_path, monkeypatch):
    from vericlaim.agents.document_agent import DocumentAgent

    def boom(self, claim, ctx):
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(DocumentAgent, "_run", boom)
    res = pipeline.run(base_claim(), tmp_path, POLICIES)
    assert res.store.agent_status["document"].value == "error"
    assert res.decision.route == "human_review"
    assert "extraction_failed" in [s.value for s in res.decision.error_states]
