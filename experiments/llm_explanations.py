"""Experiment: can a small local LLM rewrite arbiter explanations without breaking traceability?

For each claim (reference + first N dev cases) the template explanation is
rewritten by Ollama models via LiteLLM; every output goes through the 3-level
citation validator. Measures first-try validity, validity after <=2 retries,
latency and tokens. The LLM never decides.

python experiments/llm_explanations.py --models ollama/qwen2.5:3b --n-dev 12
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from vericlaim import DATA_DIR, SYNTHETIC_DIR
from vericlaim.llm import ollama_fn, rewrite
from vericlaim.orchestrator import Pipeline, run_file

OUT = Path(__file__).resolve().parent.parent / "results" / "experiments"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["ollama/qwen2.5:3b"])
    ap.add_argument("--n-dev", type=int, default=12)
    a = ap.parse_args()
    pipe = Pipeline()
    results = run_file(SYNTHETIC_DIR / "claims.json", pipeline=pipe)
    results += run_file(DATA_DIR / "generated" / "dev" / "claims.json", pipeline=pipe)[: a.n_dev]
    summary = {}
    samples = []
    for model in a.models:
        fn = ollama_fn(model)
        rows = []
        for r in results:
            d, out = rewrite(r.decision, r.store, pipe.contract_ids, fn=fn)
            rows.append({"claim_id": r.decision.claim_id, "used": out.used, "attempts": out.attempts, "rejected": out.rejected, "latency_ms": out.latency_ms, "tokens": out.tokens, "error": out.error})
            if len(samples) < 4 and out.used:
                samples.append({"model": model, "claim_id": r.decision.claim_id, "template": r.decision.explanation, "llm": d.explanation})
            print(model, r.decision.claim_id, "OK" if out.used else "FALLBACK", out.attempts, out.latency_ms, flush=True)
        n = len(rows)
        lat = [x["latency_ms"] for x in rows]
        summary[model] = {
            "n": n,
            "valid_first_try": round(sum(x["used"] and x["attempts"] == 1 for x in rows) / n, 3),
            "valid_after_retries": round(sum(x["used"] for x in rows) / n, 3),
            "fallback_to_template": round(sum(not x["used"] for x in rows) / n, 3),
            "rejections_total": sum(len(x["rejected"]) for x in rows),
            "latency_ms_mean": round(statistics.mean(lat), 1),
            "latency_ms_p95": round(sorted(lat)[int(0.95 * (n - 1))], 1),
            "tokens_mean": round(statistics.mean(x["tokens"] for x in rows), 1),
            "errors": sorted({x["error"] for x in rows if x["error"]}),
            "example_rejections": [x["rejected"][0] for x in rows if x["rejected"]][:5],
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "llm_explanations.json").write_text(json.dumps({"summary": summary, "samples": samples}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
