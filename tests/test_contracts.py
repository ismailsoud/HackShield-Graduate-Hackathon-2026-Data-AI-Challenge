"""S0 contract tests: our models load the repo data and stay compatible with the JSON contract."""

import json
from pathlib import Path

import jsonschema
import pytest

from vericlaim import CONTRACT_SCHEMA, DATA_DIR, SYNTHETIC_DIR
from vericlaim.schemas import EvidenceStore, load_claims, load_policies

SCHEMA = json.loads(CONTRACT_SCHEMA.read_text(encoding="utf-8"))
FIXTURES = sorted((Path(__file__).parent / "fixtures").glob("*.json"))


def test_sample_expected_store_roundtrip_validates():
    raw = json.loads((DATA_DIR / "sample-claim" / "expected-evidence-store.json").read_text(encoding="utf-8"))
    store = EvidenceStore.model_validate(raw)
    jsonschema.validate(store.to_contract(), SCHEMA)
    assert "ev-pdf-estimate-amount" in store.ids()


def test_empty_store_validates():
    jsonschema.validate(EvidenceStore(claim_id="CLM-X").to_contract(), SCHEMA)


def test_sample_claim_loads_with_typed_attachments():
    (claim,) = load_claims(DATA_DIR / "sample-claim" / "claim.json")
    assert claim.policy_id == "POL-SYN-001"
    assert claim.estimated_amount_eur == 1850
    assert [a.type for a in claim.attachments] == ["image", "image", "image", "pdf"]
    assert all(claim.resolve(a).exists() for a in claim.attachments)


def test_synthetic_claims_load_with_bare_paths():
    claims = load_claims(SYNTHETIC_DIR / "claims.json")
    assert [c.claim_id for c in claims] == [f"CLM-SYN-00{i}" for i in range(1, 5)]
    for c in claims:
        assert all(c.resolve(a).exists() for a in c.attachments), c.claim_id
    assert claims[3].incident.type == "mechanical_failure"


def test_policies_load():
    policies = load_policies(SYNTHETIC_DIR / "policies.json")
    assert policies["POL-SYN-AUTO-001"].deductible_eur == 300
    assert "third_party_liability" in policies["POL-SYN-AUTO-004"].coverage


@pytest.mark.parametrize("fixture", FIXTURES, ids=[f.name for f in FIXTURES])
def test_fixture_stores_validate(fixture):
    store = EvidenceStore.model_validate(json.loads(fixture.read_text(encoding="utf-8")))
    jsonschema.validate(store.to_contract(), SCHEMA)
