"""Command line entry point: python -m vericlaim run <claim.json> [--claim-id ID]."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vericlaim")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="process one claim file")
    run.add_argument("claim", help="path to a claim JSON (single claim or list)")
    run.add_argument("--claim-id", help="select one claim when the file holds a list")
    args = parser.parse_args(argv)

    if args.cmd == "run":
        # Wired to the orchestrator in S1 (task 1.4).
        raise NotImplementedError("orchestrator not implemented yet (task 1.4)")
    return 0
