"""Evaluation bench: python -m vericlaim eval --split reference|dev|test

Writes results/metrics-<split>.json and results/eval-report-<split>.md.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from vericlaim import DATA_DIR, REPO_ROOT, SYNTHETIC_DIR
from vericlaim.orchestrator import Pipeline, run_file

ROUTES = ["automatic", "human_review", "fraud_review"]


def _load(split: str) -> tuple[Path, list[dict]]:
    if split == "reference":
        labels = json.loads((SYNTHETIC_DIR / "expected-results.json").read_text(encoding="utf-8"))
        return SYNTHETIC_DIR / "claims.json", labels
    d = DATA_DIR / "generated" / split
    if not d.exists():  # e.g. data/blind (hand-written by the teammate, never seen by the rule author)
        d = DATA_DIR / split
    return d / "claims.json", json.loads((d / "labels.json").read_text(encoding="utf-8"))


def _risk_bucket(r: str) -> str:
    return "elevated" if r in ("medium", "high") else r


def _p95(xs: list[float]) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0, "tp": tp, "fp": fp, "fn": fn}


def evaluate(split: str, pipeline: Pipeline | None = None) -> tuple[dict, list[dict]]:
    claims_path, labels = _load(split)
    pipeline = pipeline or Pipeline()
    results = {r.decision.claim_id: r for r in run_file(claims_path, pipeline=pipeline)}
    rows = []
    for lab in labels:
        res = results[lab["claim_id"]]
        d = res.decision
        truth = lab.get("truth", {})
        f = res.store
        amt_ev = f.get("ev-pdf-estimate-amount")
        date_ev = f.get("ev-pdf-estimate-date")
        imgs = f.by_source("image")
        row = {
            "claim_id": lab["claim_id"],
            "scenario": lab.get("scenario", lab["claim_id"]),
            "variant": lab.get("variant"),
            "exp_decision": lab["coverage_decision"],
            "decision": d.decision,
            "exp_route": lab["route"],
            "route": d.route,
            "exp_risk": lab["fraud_risk"],
            "risk": d.fraud_risk,
            "fraud_score": d.fraud_score,
            "required": lab.get("required_citations", []),
            "citations": d.citations,
            "citation_errors": res.citation_errors,
            "error_states": [s.value for s in d.error_states],
            "expected_state": lab.get("expected_state"),
            "exp_amount": lab.get("eligible_amount_eur"),
            "amount": d.eligible_amount_eur,
            "latency_ms": res.latency_ms,
            "agent_latency": {t["step"]: t["latency_ms"] for t in res.trace},
            "agent_status": {k: v.value for k, v in res.store.agent_status.items()},
            "truth": truth,
            "pred_amount": amt_ev.attributes["amount_eur"] if amt_ev else None,
            "pred_date": date_ev.attributes["estimate_date"] if date_ev else None,
            "pred_damage": imgs[0].attributes.get("damage_present") if imgs else None,
            "pred_zones": imgs[0].attributes.get("zones") if imgs else None,
            "explanation": d.explanation,
        }
        row["ok_decision"] = row["decision"] == row["exp_decision"]
        row["ok_route"] = row["route"] == row["exp_route"]
        row["ok_clauses"] = set(row["required"]) <= set(d.citations)
        row["ok_all"] = row["ok_decision"] and row["ok_route"] and row["ok_clauses"]
        rows.append(row)
    return metrics(rows, split), rows


def metrics(rows: list[dict], split: str) -> dict:
    n = len(rows)
    m: dict = {"split": split, "n": n}
    m["decision_accuracy"] = round(sum(r["ok_decision"] for r in rows) / n, 3)
    m["route_accuracy"] = round(sum(r["ok_route"] for r in rows) / n, 3)
    m["required_clause_recall"] = round(sum(r["ok_clauses"] for r in rows) / n, 3)
    m["end_to_end_accuracy"] = round(sum(r["ok_all"] for r in rows) / n, 3)
    m["risk_accuracy_3class"] = round(sum(_risk_bucket(r["risk"]) == _risk_bucket(r["exp_risk"]) for r in rows) / n, 3)
    m["abstention_rate"] = round(sum(r["route"] != "automatic" for r in rows) / n, 3)
    m["invalid_citation_rate"] = round(sum(bool(r["citation_errors"]) or not r["citations"] for r in rows) / n, 3)
    cm = {e: {p: 0 for p in ROUTES} for e in ROUTES}
    for r in rows:
        cm[r["exp_route"]][r["route"]] += 1
    m["route_confusion"] = cm
    m["route_prf"] = {
        rt: prf(cm[rt][rt], sum(cm[e][rt] for e in ROUTES if e != rt), sum(cm[rt][p] for p in ROUTES if p != rt)) for rt in ROUTES
    }
    # fraud as binary: label fraud_review vs predicted fraud_review
    tp = sum(r["exp_route"] == "fraud_review" and r["route"] == "fraud_review" for r in rows)
    fp = sum(r["exp_route"] != "fraud_review" and r["route"] == "fraud_review" for r in rows)
    fn = sum(r["exp_route"] == "fraud_review" and r["route"] != "fraud_review" for r in rows)
    m["fraud_review"] = prf(tp, fp, fn)
    m["fraud_score_hist"] = dict(Counter(f"{min(int(r['fraud_score'] * 10), 9) / 10:.1f}" for r in rows))
    covered = [r for r in rows if r["exp_amount"] is not None and r["decision"] == "covered"]
    m["eligible_amount_exact"] = round(sum(abs((r["amount"] or 0) - r["exp_amount"]) < 0.01 for r in covered) / len(covered), 3) if covered else None
    states = [r for r in rows if r["expected_state"]]
    m["expected_state_detected"] = round(sum(r["expected_state"] in r["error_states"] for r in states) / len(states), 3) if states else None

    # extraction
    def acc(pairs):
        pairs = [(a, b) for a, b in pairs if a is not None]
        return (round(sum(a == b for a, b in pairs) / len(pairs), 3), len(pairs)) if pairs else (None, 0)

    t = [r["truth"] for r in rows]
    m["extraction"] = {
        "estimate_amount_exact": acc([(tr.get("estimate_amount_eur"), r["pred_amount"]) for tr, r in zip(t, rows)]),
        "estimate_date_exact": acc([(tr.get("estimate_date"), r["pred_date"]) for tr, r in zip(t, rows)]),
        "image_damage_present": acc([(tr.get("image_damage_present"), r["pred_damage"]) for tr, r in zip(t, rows)]),
        "image_zone": acc([(tr.get("image_zone"), (r["pred_zones"] or [None])[0] if r["pred_zones"] and len(r["pred_zones"]) == 1 else r["pred_zones"]) for tr, r in zip(t, rows)]),
    }
    lat = [r["latency_ms"] for r in rows]
    m["latency_ms"] = {"mean": round(statistics.mean(lat), 1), "p95": round(_p95(lat), 1), "max": round(max(lat), 1)}
    per_agent = defaultdict(list)
    for r in rows:
        for k, v in r["agent_latency"].items():
            per_agent[k].append(v)
    m["agent_latency_ms"] = {k: {"mean": round(statistics.mean(v), 2), "p95": round(_p95(v), 2)} for k, v in per_agent.items()}
    fails = defaultdict(int)
    for r in rows:
        for k, v in r["agent_status"].items():
            if v != "ok":
                fails[k] += 1
    m["agent_non_ok_rate"] = {k: round(v / n, 3) for k, v in fails.items()}
    by_s = defaultdict(lambda: [0, 0])
    for r in rows:
        by_s[r["scenario"]][0] += r["ok_all"]
        by_s[r["scenario"]][1] += 1
    m["by_scenario"] = {k: f"{a}/{b}" for k, (a, b) in sorted(by_s.items())}
    if any(r["variant"] for r in rows):
        seen = [r for r in rows if not r["variant"]]
        unseen = [r for r in rows if r["variant"]]
        m["seen_vs_unseen_variants"] = {
            "seen": round(sum(r["ok_all"] for r in seen) / len(seen), 3) if seen else None,
            "unseen": round(sum(r["ok_all"] for r in unseen) / len(unseen), 3) if unseen else None,
            "n_unseen": len(unseen),
        }
    m["cost_eur_per_claim"] = 0.0
    m["errors"] = [
        {k: r[k] for k in ("claim_id", "scenario", "variant", "exp_decision", "decision", "exp_route", "route", "fraud_score", "required", "citations")}
        for r in rows
        if not r["ok_all"]
    ]
    return m


def report(m: dict) -> str:
    L = [f"# Evaluation report - split `{m['split']}` (n={m['n']})", ""]
    L += ["| Metric | Value |", "| --- | ---: |"]
    for k in ("decision_accuracy", "route_accuracy", "required_clause_recall", "end_to_end_accuracy", "risk_accuracy_3class", "abstention_rate", "invalid_citation_rate", "eligible_amount_exact", "expected_state_detected", "cost_eur_per_claim"):
        L.append(f"| {k} | {m[k]} |")
    L.append(f"| latency mean / p95 (ms) | {m['latency_ms']['mean']} / {m['latency_ms']['p95']} |")
    L += ["", "## Route confusion (rows = expected, cols = predicted)", "", "| expected \\ predicted | " + " | ".join(ROUTES) + " |", "| --- |" + " ---: |" * 3]
    for e in ROUTES:
        L.append(f"| {e} | " + " | ".join(str(m["route_confusion"][e][p]) for p in ROUTES) + " |")
    L += ["", "## Per-route precision / recall", "", "| route | precision | recall | F1 |", "| --- | ---: | ---: | ---: |"]
    for rt, v in m["route_prf"].items():
        L.append(f"| {rt} | {v['precision']} | {v['recall']} | {v['f1']} |")
    fr = m["fraud_review"]
    L += ["", f"**Fraud review (binary)**: precision {fr['precision']}, recall {fr['recall']}, F1 {fr['f1']} (TP {fr['tp']}, FP {fr['fp']}, FN {fr['fn']})", ""]
    L += ["Fraud score histogram: " + ", ".join(f"{k}: {v}" for k, v in sorted(m["fraud_score_hist"].items())), ""]
    L += ["## Extraction", "", "| field | accuracy | n |", "| --- | ---: | ---: |"]
    for k, (a, nn) in m["extraction"].items():
        L.append(f"| {k} | {a} | {nn} |")
    L += ["", "## Latency per step (ms)", "", "| step | mean | p95 |", "| --- | ---: | ---: |"]
    for k, v in m["agent_latency_ms"].items():
        L.append(f"| {k} | {v['mean']} | {v['p95']} |")
    if m["agent_non_ok_rate"]:
        L += ["", "Non-ok status rate per agent: " + ", ".join(f"{k} {v}" for k, v in m["agent_non_ok_rate"].items())]
    L += ["", "## End-to-end accuracy by scenario", "", "| scenario | correct |", "| --- | ---: |"]
    L += [f"| {k} | {v} |" for k, v in m["by_scenario"].items()]
    if "seen_vs_unseen_variants" in m:
        s = m["seen_vs_unseen_variants"]
        L += ["", f"Seen templates: {s['seen']} - unseen test-only variants: {s['unseen']} (n={s['n_unseen']})"]
    if m["errors"]:
        L += ["", "## Errors", "", "| claim | scenario | variant | expected | predicted | score |", "| --- | --- | --- | --- | --- | ---: |"]
        for e in m["errors"]:
            L.append(f"| {e['claim_id']} | {e['scenario']} | {e['variant'] or ''} | {e['exp_decision']}/{e['exp_route']} | {e['decision']}/{e['route']} | {e['fraud_score']} |")
    return "\n".join(L) + "\n"


def main(split: str = "reference", out: str | None = None) -> int:
    m, rows = evaluate(split)
    out_dir = Path(out) if out else REPO_ROOT / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"metrics-{split}.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / f"eval-report-{split}.md").write_text(report(m), encoding="utf-8")
    print(
        f"[{split}] n={m['n']} e2e={m['end_to_end_accuracy']} decision={m['decision_accuracy']} route={m['route_accuracy']} "
        f"clauses={m['required_clause_recall']} invalid_cit={m['invalid_citation_rate']} fraud_F1={m['fraud_review']['f1']} "
        f"p95={m['latency_ms']['p95']}ms"
    )
    return 0
