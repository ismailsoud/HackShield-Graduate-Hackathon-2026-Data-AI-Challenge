"""VeriClaim - traceable auto-claim triage prototype (team E30)."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CONTRACT_SCHEMA = REPO_ROOT / "contracts" / "evidence-store.schema.json"
SYNTHETIC_DIR = DATA_DIR / "synthetic-dataset"
CONTRACT_MD = SYNTHETIC_DIR / "contracts" / "auto-policy-synthetic.md"
