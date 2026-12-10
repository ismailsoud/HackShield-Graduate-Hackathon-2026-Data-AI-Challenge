"""Command line entry point.

python -m vericlaim run data/synthetic-dataset/claims.json [--claim-id CLM-SYN-001] [--out results/runs]
python -m vericlaim eval --split reference|dev|test
"""

from __future__ import annotations

import argparse
import json
import sys

from vericlaim import REPO_ROOT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vericlaim")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="process a claim file (one claim or a list)")
    run.add_argument("claim")
    run.add_argument("--claim-id")
    run.add_argument("--policies", help="policies.json (default: next to the claim file)")
    run.add_argument("--out", default=str(REPO_ROOT / "results" / "runs"))
    run.add_argument("--quiet", action="store_true")
    ev = sub.add_parser("eval", help="run the evaluation bench")
    ev.add_argument("--split", default="reference", choices=["reference", "dev", "test", "blind"])
    ev.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.cmd == "run":
        from vericlaim.orchestrator import run_file, save

        for res in run_file(args.claim, args.claim_id, args.policies):
            save(res, args.out)
            d = res.decision.model_dump(mode="json", exclude={"letter"})
            if not args.quiet:
                print(json.dumps(d, indent=2, ensure_ascii=False))
            else:
                print(f"{d['claim_id']}: {d['decision']} / {d['route']} / risk={d['fraud_risk']} ({res.latency_ms:.0f} ms)")
        return 0
    if args.cmd == "eval":
        from vericlaim.bench.run_eval import main as eval_main

        return eval_main(args.split, args.out)
    return 1
