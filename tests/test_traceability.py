"""Blind arbiter, citation validator and LLM rejection path."""

import builtins
import io
import pathlib

import pytest

from vericlaim.arbiter import arbitrate
from vericlaim.citations import validate
from vericlaim.llm import rewrite

CONTRACT_IDS = {f"C-0{i}" for i in range(1, 6)}


def test_arbiter_is_blind_to_raw_files(reference_results, monkeypatch):
    """Arbiter re-run with every file read forbidden must give the same decision."""
    stores = {cid: r.store.model_copy(deep=True) for cid, r in reference_results.items()}

    def forbidden(*a, **k):
        raise AssertionError("arbiter tried to read a raw file")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(io, "open", forbidden)
    monkeypatch.setattr(pathlib.Path, "read_text", forbidden)
    monkeypatch.setattr(pathlib.Path, "read_bytes", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    for cid, store in stores.items():
        d = arbitrate(store)
        ref = reference_results[cid].decision
        assert (d.decision, d.route, d.citations) == (ref.decision, ref.route, ref.citations)


def test_invented_evidence_id_rejected(reference_results):
    res = reference_results["CLM-SYN-001"]
    bad = res.decision.model_copy(update={"citations": [*res.decision.citations, "ev-image-invented"]})
    rep = validate(bad, res.store, CONTRACT_IDS)
    assert not rep.valid and any("ev-image-invented" in e for e in rep.errors)


def test_nonexistent_clause_rejected(reference_results):
    res = reference_results["CLM-SYN-001"]
    bad = res.decision.model_copy(update={"citations": [*res.decision.citations, "C-99"]})
    assert not validate(bad, res.store, CONTRACT_IDS).valid


def test_unretrieved_clause_rejected(reference_results):
    res = reference_results["CLM-SYN-001"]
    store = res.store.model_copy(deep=True)
    store.evidences = [e for e in store.evidences if e.evidence_id != "ev-contract-c-05"]
    assert not validate(res.decision, store, CONTRACT_IDS).valid


def test_unsupported_amount_rejected(reference_results):
    res = reference_results["CLM-SYN-001"]
    bad = res.decision.model_copy(update={"explanation": res.decision.explanation.replace("= 1550 EUR", "= 1950 EUR")})
    rep = validate(bad, res.store, CONTRACT_IDS)
    assert not rep.valid and any("1950" in e for e in rep.errors)


def test_relevance_fraud_review_needs_c04(reference_results):
    res = reference_results["CLM-SYN-003"]
    bad = res.decision.model_copy(update={"citations": [c for c in res.decision.citations if c not in ("C-04", "ev-contract-c-04")], "explanation": "Revue fraude."})
    assert any(e.startswith("L3") for e in validate(bad, res.store, CONTRACT_IDS).errors)


def test_llm_inventing_citation_is_rejected_then_fallback(reference_results):
    res = reference_results["CLM-SYN-001"]
    calls = []

    def lying_llm(prompt):
        calls.append(prompt)
        return "Couvert [C-01] grace a la photo [ev-image-hallucinated]."

    d, out = rewrite(res.decision, res.store, CONTRACT_IDS, fn=lying_llm)
    assert out.used is False and out.attempts == 3 and len(out.rejected) == 3
    assert d.explanation == res.decision.explanation  # template kept
    assert "REJETEE" in calls[-1]


def test_llm_valid_rewrite_is_accepted(reference_results):
    res = reference_results["CLM-SYN-001"]
    d, out = rewrite(res.decision, res.store, CONTRACT_IDS, fn=lambda p: "Votre sinistre est couvert [C-01]. Franchise deduite [C-05].")
    assert out.used and d.explanation.startswith("Votre sinistre")


def test_llm_down_keeps_template(reference_results):
    res = reference_results["CLM-SYN-001"]

    def down(prompt):
        raise ConnectionError("ollama unreachable")

    d, out = rewrite(res.decision, res.store, CONTRACT_IDS, fn=down)
    assert not out.used and "ConnectionError" in out.error and d == res.decision


@pytest.mark.parametrize("cid", ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"])
def test_pipeline_output_passes_validator(reference_results, cid):
    res = reference_results[cid]
    assert validate(res.decision, res.store, CONTRACT_IDS).valid


def test_llm_dropping_references_is_rejected(reference_results):
    res = reference_results["CLM-SYN-001"]
    d, out = rewrite(res.decision, res.store, CONTRACT_IDS, fn=lambda p: "Votre sinistre est couvert, montant 1550 EUR.")
    assert not out.used and any("not referenced" in r for r in out.rejected)
