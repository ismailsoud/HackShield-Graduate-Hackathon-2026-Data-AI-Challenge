import os

import pytest

os.environ.setdefault("VERICLAIM_OFFLINE", "1")
os.environ.setdefault("VERICLAIM_VISION", "none")
os.environ.setdefault("VERICLAIM_RETRIEVER", "bm25")

from vericlaim import SYNTHETIC_DIR  # noqa: E402
from vericlaim.orchestrator import Pipeline, run_file  # noqa: E402


@pytest.fixture(scope="session")
def pipeline():
    return Pipeline()


@pytest.fixture(scope="session")
def reference_results(pipeline):
    return {r.decision.claim_id: r for r in run_file(SYNTHETIC_DIR / "claims.json", pipeline=pipeline)}
