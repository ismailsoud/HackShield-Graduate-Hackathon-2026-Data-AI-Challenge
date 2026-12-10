# VeriClaim — Team E30 Checkpoints & Tasks (5-hour build)

> Rationale: [PLAN.md](PLAN.md). Times are **Moroccan time**. **Development budget: 5 h (Thu 19:30 → 00:30).** Deadline Fri Dec 11 12:00.
> **A** = `ismailsoud` · **B** = `KkiRri-Socket` · ⬆ = gate, then A pushes `team-e30` to the central repo.
> Rule: if a task runs past its slot, **cut it, don't extend it**. A working, measured chain beats features.

## Timeline

| Slot | Time | Outcome | ⬆ central | Status |
| --- | --- | --- | --- | --- |
| S0 | 19:30 – 19:50 (20 min) | Skeleton, schemas, fixtures, CI | ⬆ 0 (creates the team branch) | ☐ |
| S1 | 19:50 – 21:50 (2 h) | **The 4 reference cases pass end-to-end** | ⬆ 1 ~21:50 | ☐ |
| S2 | 21:50 – 23:20 (1 h 30) | Generated dev/test, eval metrics, perturbations, blind test, citation checks | ⬆ 2 ~23:20 | ☐ |
| S3 | 23:20 – 00:30 (1 h 10) | Test-split report, Streamlit page, README, limitations | ⬆ final ~00:30 | ☐ |
| Morning | Fri 09:00 – 11:30 | Slides + rehearsal + final check only (**no new code**) | fixes only | ☐ |

Split: **A = pipeline, contract retrieval, arbiter, citations, CLI, UI, README.** **B = specialist agents, fraud/consistency, generator, evaluation, limitations, slides.**

---

## S0 — Setup (19:30 – 19:50)

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 0.1 | A | Fork remotes + `team-e30` + plan docs | ✅ done |
| 0.2 | A | Add B as a collaborator on the fork | B accepted |
| 0.3 | B | Clone the fork, `git checkout team-e30`, add `upstream` (PLAN §7) | Remotes OK |
| 0.4 | A | Skeleton: `vericlaim/` package, `pyproject.toml` (pydantic, pypdf, rank-bm25, streamlit, pytest, jsonschema), CI `pytest -q` | `pip install -e .[dev]` works on both machines |
| 0.5 | A | `schemas.py`: Claim (both attachment formats), Policy, Evidence, EvidenceStore, AgentResult, Decision, ErrorState + contract test against `contracts/evidence-store.schema.json` | Pushed. **Contract frozen** |
| 0.6 | B | `.gitignore` additions + EvidenceStore fixtures for SYN-001..004 in `tests/fixtures/` | 4 fixtures validate |
| 0.7 | A | ⬆ 0: `git push upstream team-e30` | Branch visible on the central repo |

---

## S1 — Walking skeleton (19:50 – 21:50) ⬆ 1

A codes against B's fixtures; B's agents must reproduce those fixtures, so the two of you work in parallel.

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 1.1 | A | `intake.py`: required fields, file exists, ext → type, policy lookup → `invalid_input` | Malformed / unknown policy / `.exe` rejected |
| 1.2 | A | `contract_agent.py`: parse the contract md → clauses; BM25 query from claim facts → `ev-contract-c-0x`; policy facts → `ev-policy-*` | Required clauses retrieved for the 4 cases |
| 1.3 | A | `arbiter.py`: ADR-001 decision order (PLAN §3), **EvidenceStore only**, eligible amount; template explanation + letter | Fixture tests green for the 4 cases |
| 1.4 | A | `orchestrator.py` (agents in a thread pool, exceptions → `status=error`, JSONL trace with latency) + `cli.py run` → `results/example-decision.json` | One command produces the decision |
| 1.5 | B | `form_agent.py` → `ev-form-*` | Parity with the fixtures |
| 1.6 | B | `document_agent.py`: txt + PDF (pypdf) → amount, date, zone; blank → `low_quality`, corrupt → `extraction_failed` | 1850 / 2026-11-18 extracted |
| 1.7 | B | `image_agent.py`: SVG backend (title/desc + red zone) → damage_present, zone, severity | SYN-002 bumper → no damage |
| 1.8 | B | `fraud_agent.py` + consistency: estimate date < incident, amount ratio, zone/severity mismatch; each signal cites evidence ids; weighted score | SYN-003 high, SYN-001 low |
| 1.9 | Both | `tests/test_reference_cases.py`: **the 4 cases pass through the real agents** | CI green |
| 1.10 | A | **Gate ⬆ 1** → push central, tag `s1` | — |

---

## S2 — Evaluation + traceability (21:50 – 23:20) ⬆ 2

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 2.1 | A | `citations.py`: existence check (ev ids in the store, clause ids in the contract) + support check (the amount in the explanation = evidence amount − deductible) → failure = `citation_invalid` → human_review | Invented id rejected (test) |
| 2.2 | A | Blind arbiter test: arbiter run on the saved store with the attachments renamed → same decision | Green |
| 2.3 | A | Make sure all 5 error states are reachable; list each state with its triggering test in the README | Done |
| 2.4 | B | `scripts/generate_cases.py`: ~8 templates (PLAN §4), SVG/txt variants + labels; **dev = seed 1 / 20 cases, test = seed 2 / 60 cases**; commit `results/test-split.sha256` | Both splits generated |
| 2.5 | B | `scripts/run_eval.py` → `results/metrics.json`: decision accuracy, route confusion matrix, abstention rate, invalid-citation rate, fraud P/R/F1, field exact-match, latency mean/p95, per-agent failures | Runs on dev |
| 2.6 | B | Tune fraud thresholds **on dev only**; 4–5 perturbation tests (drop attachment, shift date, inflate amount, corrupt PDF, malformed JSON) | Green |
| 2.7 | A | **Gate ⬆ 2** → push central, tag `s2` | — |

---

## S3 — Report, UI, docs (23:20 – 00:30) ⬆ final

| ID | Owner | Task | Done when |
| --- | --- | --- | --- |
| 3.1 | B | Run eval on **test once** → `results/metrics.json` + `results/eval-report.md` (tables, 2 FP/FN examples, latency, cost = €0 offline) | Committed |
| 3.2 | A | `ui/app.py` (one Streamlit page): select a claim → evidence table → decision + citations + fraud signals → letter; a "send to human review" button writing `results/reviews.jsonl` | `streamlit run ui/app.py` works |
| 3.3 | A | README team section: install, run, eval, UI, architecture, technical choices, deterministic vs probabilistic | B runs it from scratch |
| 3.4 | B | `docs/LIMITATIONS.md` + fill in `SUBMISSION.md` | Done |
| 3.5 | A | **Final gate ⬆** (checklist below) → push central, tag `v1.0-submission` | Central branch shows the final commit |

## Gate checklist (each ⬆)

- [ ] CI green; the 4 reference tests pass
- [ ] `results/` files regenerated from this commit
- [ ] `git ls-files | Select-String '\.env$|\.pt$|vehide/|kaggle/'` returns nothing
- [ ] Both agree in chat → `git push upstream team-e30` (**never `main`**)

## Morning (Fri 09:00 – 11:30): no new features

- [ ] Fresh pull, tests green
- [ ] 6 slides: problem, architecture, demo SYN-001 / SYN-003 / degraded case, test numbers, limitations
- [ ] One timed rehearsal (< 8 min) + answers to the 5 SUBMISSION questions
- [ ] Final check of the central `team-e30` branch before 12:00

## Cut list (dropped for time, listed as "next steps" in LIMITATIONS)

LLM explanations (Ollama), dense retrieval + reranker, VehiDE/YOLO vision model, audio, FastAPI, Supabase/Langfuse, full review portal.
