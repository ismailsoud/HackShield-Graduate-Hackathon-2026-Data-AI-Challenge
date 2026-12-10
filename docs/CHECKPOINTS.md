# VeriClaim — Team E30 Checkpoints & Tasks

> Rationale: [PLAN.md](PLAN.md). Tick boxes in the PR that completes the task. Times are **Moroccan time**; deadline **Fri Dec 11 12:00**.
> **A** = `ismailsoud` · **B** = `KkiRri-Socket` · ⬆ = sprint gate, then A pushes to central `team-e30`.

## Timeline

| Sprint | Window | Outcome | ⬆ central push | Status |
| --- | --- | --- | --- | --- |
| S0 | Thu 19:30 – 20:15 | Repo + CI + schemas + fixtures + ADR-001 | ⬆ 0 (creates the team branch) | ☐ |
| S1 | Thu 20:15 – 23:30 | **Walking skeleton**: the 4 reference cases pass end-to-end, offline | ⬆ 1 ~23:30 | ☐ |
| S2 | Thu 23:30 – Fri 02:30 | Traceability + robustness + generated dev/test + metrics; **test split frozen** | ⬆ 2 ~02:30 | ☐ |
| — | 02:30 – 07:30 | **Sleep** (a non-negotiable 5 h) | — | — |
| S3 | Fri 07:30 – 09:45 | Final evaluation report + Streamlit portal | ⬆ 3 ~09:45 | ☐ |
| S4 | Fri 09:45 – 11:00 | README, limitations, SUBMISSION, slides, rehearsal | — | ☐ |
| Freeze | Fri 11:00 – 11:30 | Final gate → final push + tag `v1.0-submission` | ⬆ final ≤ 11:30 | ☐ |
| Buffer | 11:30 – 12:00 | Fixes only, nothing new | — | — |

Split: **A = pipeline, contract RAG, arbiter, traceability, CLI, UI, README.** **B = specialist agents, fraud/consistency, data generator, evaluation, slides.**

---

## S0 — Setup & contracts (19:30 – 20:15)

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 0.1 | A | Fork remotes (`origin` = fork, `upstream` = central), branch `team-e30`, plan docs pushed | ✅ done |
| 0.2 | A | Add B as a collaborator on the fork (Settings → Collaborators) | B has accepted |
| 0.3 | B | Clone the fork, `git checkout team-e30`, add `upstream` (PLAN §7) | `git remote -v` shows both |
| 0.4 | A | Skeleton: `vericlaim/` package, `pyproject.toml` (pydantic, pypdf, rank-bm25, reportlab, streamlit, pytest, jsonschema), `python -m vericlaim` entrypoint | `pip install -e .[dev]` works on both machines |
| 0.5 | A | `.github/workflows/ci.yml`: `pytest -q` with `VERICLAIM_OFFLINE=1` | CI runs on the first PR |
| 0.6 | A | `schemas.py`: Claim (handles both attachment formats), Policy, Evidence, EvidenceStore, AgentResult, Decision, ErrorState | Merged; **contract frozen** |
| 0.7 | A | `tests/test_contracts.py`: our schema is compatible with `contracts/evidence-store.schema.json`; `expected-evidence-store.json` loads | Green |
| 0.8 | B | `.gitignore` additions: `data/vehide/*` (keep README), `data/kaggle/`, `models/`, `*.pt`, `.venv/`, `results/runs/` | Merged |
| 0.9 | B | Hand-written EvidenceStore fixtures for SYN-001..004 in `tests/fixtures/` (ids per PLAN §5) | 4 files validate |
| 0.10 | Both | `docs/ADR.md`: ADR-001 decision order (PLAN §3), ADR-002 offline-first stack, ADR-003 evidence-id convention | Merged |
| 0.11 | Both | `tests/test_reference_cases.py` written as `xfail` | Collected |
| 0.12 | A | ⬆ 0: push `team-e30` to central so the team branch exists | Branch visible on the central repo |

---

## S1 — Walking skeleton (20:15 – 23:30) ⬆ 1

A builds against B's fixtures, and B's agents must reproduce those fixtures, so both work in parallel.

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 1.1 | A | `intake.py`: required fields, attachment exists, ext → type, policy lookup → `invalid_input` + reasons | Tests: malformed JSON, unknown policy, `.exe` |
| 1.2 | A | `orchestrator.py`: static graph, specialists in a thread pool, any exception → `AgentResult(status=error)`, the graph always finishes, JSONL trace (step, status, latency_ms) | A crashing agent still yields a Decision |
| 1.3 | A | `contract_agent.py`: parse `auto-policy-synthetic.md` → clauses; BM25 query built from claim facts → `ev-contract-c-0x`; policy facts → `ev-policy-*` | Required clauses in the top 3 for the 4 cases |
| 1.4 | A | `arbiter.py`: ADR-001 rules, reads the EvidenceStore only; eligible amount | Fixture-based tests green for the 4 cases |
| 1.5 | A | `citations.py` level 1 (existence) + rejection → `citation_invalid` | An invented id is rejected |
| 1.6 | A | `letter_writer.py` template + `cli.py run` → `results/example-decision.json` + store dump | Output matches RESULTS_EXPECTATIONS shape |
| 1.7 | B | `form_agent.py` → `ev-form-*` | Parity with the fixtures |
| 1.8 | B | `document_agent.py`: txt + PDF (pypdf) → amount, date, zone; blank → `low_quality`, corrupt → `extraction_failed` | Extracts 1850 / 2026-11-18 / zone |
| 1.9 | B | `image_agent.py`: SVG backend (title/desc + red-zone geometry) → damage_present, zone, severity, `backend=svg`; empty/tiny raster → `low_quality` | SYN-002 bumper → `damage_present=false` |
| 1.10 | B | `consistency_agent.py` + `fraud_agent.py`: signals (estimate date < incident, amount ratio, zone and severity mismatch, type vs estimate), each signal cites evidence ids, weighted score | SYN-003 high, SYN-001 low |
| 1.11 | Both | Remove `xfail`: **the 4 reference cases pass end-to-end** from the real agents | CI green |
| 1.12 | A | **Gate ⬆ 1** (PLAN §7 checklist) → push central, tag `s1-validated` | Central branch updated |

> After ⬆ 1 we have a submittable prototype. Everything after this improves the grade.

---

## S2 — Traceability, robustness, evaluation data (23:30 – 02:30) ⬆ 2

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 2.1 | A | Citation validator **levels 2 & 3** (numbers/dates match the evidence; clause retrieved and of the right type) + regenerate up to 2 times, else `citation_invalid` → human_review | Unit tests with wrong explanations |
| 2.2 | A | **Blind arbiter test**: rename the attachments + monkeypatch file reads → same decision | `test_blind_arbiter.py` green |
| 2.3 | A | Mock-LLM test: the explanation cites a non-existent id → rejected, regenerated, then the fallback is used; this is visible in the trace | Green |
| 2.4 | A | Arbiter grey zone: low confidence / ambiguous consistency → human_review; every one of the 5 error states reachable | Table "state → triggering test" in the PR |
| 2.5 | B | `scripts/generate_cases.py`: templates from PLAN §4 + generated SVG/txt/PDF/degraded attachments + labels and `injected_signals`; dev = seed 1, n 40 | Dev cases validate with `Claim` |
| 2.6 | B | `eval/perturb.py` + `tests/test_perturbations.py`: drop attachment, shift date, inflate amount, corrupt/blank PDF, unsupported ext, malformed JSON | Each asserts the expected state + a valid Decision |
| 2.7 | B | `scripts/run_eval.py` + `eval/metrics.py` (all metrics in PLAN §6) → `results/metrics.json` | Runs on dev |
| 2.8 | B | Tune fraud weights and thresholds **on dev only**; record them in ADR-004 | Dev numbers in the PR |
| 2.9 | B | Generate the **test split (seed 2, n 100)**, commit `results/test-split.sha256`. **No tuning on test after this** | Hash committed |
| 2.10 | A | **Gate ⬆ 2** → push central, tag `s2-validated` | Central branch updated |

Optional if ahead of schedule: A adds `bge-small` dense retrieval + rank fusion to the contract agent and measures clause recall@3 on dev.

---

## S3 — Final evaluation + portal (Fri 07:30 – 09:45) ⬆ 3

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 3.0 | Both | Pull, run the full suite + `eval --split dev` (a sanity check after sleep) | Green |
| 3.1 | B | Run `eval --split test` **once** → `results/metrics.json`; `eval/report.py` → `results/eval-report.md` (tables, confusion matrices, score histogram, 2–3 FP/FN examples, per-agent failures, latency p95, cost) | Report readable on its own |
| 3.2 | B | Manual support audit of 10 random decisions → % in the report | Done |
| 3.3 | A | `ui/app.py` (Streamlit): pick or upload a claim → specialist outputs → EvidenceStore table → decision + clickable citations → fraud signals → letter | Works offline |
| 3.4 | A | Review queue tab: list the human_review/fraud_review claims, approve/override with a reason → `results/reviews.jsonl`; a metrics tab reads `metrics.json` | Override persists |
| 3.5 | A | **Gate ⬆ 3** → push central, tag `s3-validated` | Central branch updated |

---

## S4 — Docs & demo (09:45 – 11:00)

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 4.1 | A | Team section in `README.md`: install, `run`, `eval`, UI launch, offline mode, architecture, technical choices (link ADR.md) | B runs it successfully |
| 4.2 | B | `docs/LIMITATIONS.md`: synthetic bias, dev/test template similarity, SVG-only image backend, no audio, small contract, rule-based arbiter, next steps (VehiDE model, LLM arbiter, Supabase/Langfuse) | Merged |
| 4.3 | Both | Fill in `SUBMISSION.md` honestly | All boxes addressed |
| 4.4 | B | 6–7 slides (PLAN §9) with test-split numbers; the VehiDE licence is mentioned only if it was used | Ready |
| 4.5 | Both | One timed rehearsal (< 8 min) + answers to the 5 SUBMISSION questions; a backup screen recording | Done |

## Freeze (11:00 – 11:30) ⬆ final

- [ ] CI green, the 4 reference tests + perturbations + blind test pass
- [ ] `results/example-decision.json`, `metrics.json` and `eval-report.md` come from this commit
- [ ] README verified by B
- [ ] `git ls-files` scan clean (no `.env`, tokens, datasets, weights)
- [ ] Both agree → `git push upstream team-e30` → `git tag v1.0-submission ; git push origin --tags ; git push upstream v1.0-submission`
- [ ] Check on github.com that the central `team-e30` branch shows the final commit

## Stretch (only if a sprint finishes early; never after 11:00)

- [ ] Optional LLM wording: upgrade Ollama, `ollama pull qwen2.5:3b`, explanation/letter via LiteLLM, validated by `citations.py`, template fallback
- [ ] Dense retrieval (`bge-small`) + rank fusion in the contract agent
- [ ] VehiDE: download a small subset and show the image agent's real-photo interface (`low_quality` check + documented gap)
- [ ] FastAPI endpoint wrapping the orchestrator
