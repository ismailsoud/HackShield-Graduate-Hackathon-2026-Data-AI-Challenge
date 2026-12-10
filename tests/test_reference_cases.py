"""The 4 cases of EVALUATOR_GUIDE.md, through the real agents."""

import json

import jsonschema
import pytest

from vericlaim import CONTRACT_SCHEMA, SYNTHETIC_DIR

EXPECTED = {e["claim_id"]: e for e in json.loads((SYNTHETIC_DIR / "expected-results.json").read_text(encoding="utf-8"))}
SCHEMA = json.loads(CONTRACT_SCHEMA.read_text(encoding="utf-8"))


@pytest.mark.parametrize("cid", sorted(EXPECTED))
def test_decision_route_risk_and_citations(reference_results, cid):
    exp, res = EXPECTED[cid], reference_results[cid]
    d = res.decision
    assert d.decision == exp["coverage_decision"]
    assert d.route == exp["route"]
    assert d.fraud_risk == exp["fraud_risk"]
    assert set(exp["required_citations"]) <= set(d.citations)
    assert not res.citation_errors
    assert d.needs_human_review == (exp["route"] != "automatic")


@pytest.mark.parametrize("cid", sorted(EXPECTED))
def test_store_matches_json_contract(reference_results, cid):
    jsonschema.validate(reference_results[cid].store.to_contract(), SCHEMA)


def test_syn001_amount_is_estimate_minus_deductible(reference_results):
    assert reference_results["CLM-SYN-001"].decision.eligible_amount_eur == 1550


def test_syn003_flags_contradictions_without_accusing(reference_results):
    d = reference_results["CLM-SYN-003"].decision
    codes = {s.code for s in reference_results["CLM-SYN-003"].store.fraud.details}
    assert {"estimate_before_incident", "amount_mismatch_major"} <= codes
    assert "fraude averee" not in d.explanation.lower()
    assert "n'est pas une preuve" in d.explanation


def test_syn004_exclusion_short_circuits_fraud(reference_results):
    store = reference_results["CLM-SYN-004"].store
    assert store.fraud.assessed is False and store.fraud.score == 0
    assert all(s.startswith("info") for s in store.fraud.signals)


def test_every_citation_exists(reference_results):
    for res in reference_results.values():
        ids = res.store.ids()
        for c in res.decision.citations:
            assert c in ids or f"ev-contract-{c.lower()}" in ids


def test_sample_claim_demo(pipeline):
    from vericlaim import DATA_DIR
    from vericlaim.orchestrator import run_file

    (res,) = run_file(DATA_DIR / "sample-claim" / "claim.json", pipeline=pipeline)
    assert res.decision.decision == "covered" and res.decision.eligible_amount_eur == 1550
