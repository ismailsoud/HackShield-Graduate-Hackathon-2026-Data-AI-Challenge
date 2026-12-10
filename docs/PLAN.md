# VeriClaim — Team E30 Sprint Plan

> Hackathon window (Moroccan time): **Wed Dec 9 12:00 → Fri Dec 11 12:00**. This plan starts **Thu Dec 10 ~19:30**, leaving about **16 h**.
> Task tracking: [CHECKPOINTS.md](CHECKPOINTS.md).
> **A** = `ismailsoud` (fork owner, integrator, pushes to the central repo) · **B** = `KkiRri-Socket`

---

## 1. Constraints that shape the plan

| Fact | Consequence |
| --- | --- |
| ~16 h left, including the night | Walking skeleton first, then harden. No model training. |
| No GPU, 16 GB RAM, Ollama 0.3.9 not running | The **default path is deterministic and offline**. LLM features (explanation wording) are an optional extra with a fallback. No vision LLM, no YOLO training. |
| No `gh` CLI | Pull requests are opened in the GitHub web UI (or install it: `winget install GitHub.cli`). |
| Organiser email: "push your team branch **regularly**" | Push to central `team-e30` at the end of **every** sprint, not only at the end. |
| Grading rewards measured results on unseen cases (15 pts) | Our own generated **test split**, frozen before tuning ends. |

**Scope = "Intermediate", complete and measured, plus the cheap Advanced items** (blind arbiter + test, 3-level citation validator, perturbation bench, Streamlit review portal).
**Out of scope:** audio, YOLO/VehiDE training, Supabase, Langfuse, Next.js. These go in the limitations and "next steps".

---

## 2. Grading map

| Criterion (pts) | How we score it | Owner |
| --- | --- | --- |
| Working & complete (25) | `python -m vericlaim run <claim>` on any case, all 5 error states reachable, README reproducible | A |
| Multimodal (20) | form + document (txt/PDF) + image in one EvidenceStore; cross-modal conflicts (date, amount, zone, severity) detected | B |
| Fraud & decision (15) | weighted signals that cite evidence ids; thresholds set on dev; FP/FN discussed; human review | B / A |
| Evaluation (15) | dev/test split, perturbations, per-stage errors, latency p95, cost | B |
| Traceability (10) | blind arbiter test, 3-level citation validator, rejection observable | A |
| Code & docs (10) | tests, schemas, README, limitations, no secrets | Both |
| Presentation (5) | normal case + suspicious case + degraded case + numbers | Both |

---

## 3. The 4 reference cases — traps and decision order

| Case | Facts in the data | Expected | Trap |
| --- | --- | --- | --- |
| SYN-001 | collision 11-17, policy valid, `collision_damage` covered, image: left-door damage, estimate 1850 € dated 11-18, deductible 300 | `covered`, automatic, low, **1550 €**, cite C-01, C-05 | — |
| SYN-002 | "front impact", declared 4200 €, only attachment = **front-bumper image with NO damage**, no estimate | `undetermined`, human_review, unknown, cite C-03 | Must not be treated as fraud. The C-03 evidence rule runs before fraud scoring |
| SYN-003 | incident **11-25**, declared **9800 €**, "major damage"; estimate **1850 € dated 11-18** (before the incident) | `undetermined`, fraud_review, high, cite C-01, C-04 | Flag the contradictions, never accuse |
| SYN-004 | `mechanical_failure`; policy covers only `third_party_liability`; same old estimate attached | `not_covered`, automatic, **low**, cite C-02 | A naive fraud score goes high because of the date and amount. The exclusion short-circuits fraud |

**Decision order (ADR-001), implemented in the arbiter:**

1. **Intake**: malformed claim, unknown policy or unsupported file → `invalid_input` → human_review.
2. **Eligibility**: incident date outside the policy dates → `not_covered`. Incident type excluded or not in the coverage list (RAG finds the clause) → `not_covered`, automatic, cite the exclusion. Fraud is "not assessed (excluded)" and the risk is reported as `low`.
3. **Evidence sufficiency (C-03)**: needs a description, an image with `damage_present=true` and a readable repair document. If any is missing or unusable → `undetermined`, human_review, risk `unknown`.
4. **Consistency/fraud (C-04)**: score ≥ fraud threshold or consistency `inconsistent` → `undetermined`, fraud_review.
5. **Ambiguity**: low confidence, consistency `ambiguous`, or a score in the grey zone → human_review.
6. **Covered**: eligible amount = `min(document amount, declared amount) − deductible`, floored at 0. Cite C-01 and C-05 plus the evidence ids.

The same rules must also work on the generated test split; tuning only on these 4 cases is a red flag in the evaluator guide.

---

## 4. Data plan

| Source | Use | In git? |
| --- | --- | --- |
| `data/synthetic-dataset` (4 cases, policies, contract C-01..C-05) | reference tests + RAG corpus | yes |
| `data/sample-claim` (3 SVG images, estimate txt) | demo, attachments of the 4 cases | yes |
| **Generated cases** (`scripts/generate_cases.py`, seeded) | **dev** split (seed 1, ~40 cases) for tuning; **test** split (seed 2, ~100 cases) **frozen at the end of Sprint 2** with its SHA-256 in `results/test-split.sha256` | yes (all synthetic, small) |
| Generated attachments: SVGs templated from the samples (zone/severity/no-damage variants), estimate txt + PDF (reportlab), degraded files (blank PDF, corrupt bytes, empty image, `.exe`) | multimodal + error-state tests | yes (small) |
| VehiDE (Kaggle, Apache 2.0, 2.35 GB) | **stretch only**: show the image agent interface on real photos; cite it in the limitations | no, gitignored |

Generator scenario templates and labels:

| Template | Label |
| --- | --- |
| clean covered collision | covered / automatic / low |
| missing estimate · missing image · image shows no damage · unreadable document | undetermined / human_review / unknown |
| estimate dated before incident · amount inflated ×1.5–5 · zone mismatch · severity mismatch | undetermined / fraud_review / high |
| mechanical failure · type not in coverage (e.g. theft without theft cover) · incident outside policy period | not_covered / automatic / low |
| malformed JSON · unknown policy · unsupported file type | invalid_input → human_review |

Each generated case also stores `injected_signals` so fraud precision and recall can be computed.

---

## 5. Architecture & layout

```text
vericlaim/
  schemas.py            Claim (both attachment formats), Policy, Evidence, EvidenceStore, AgentResult, Decision, ErrorState
  intake.py             validation + normalisation → invalid_input
  agents/
    form_agent.py       → ev-form-*  (incident date, type, declared amount, description, declared_at)
    document_agent.py   txt/PDF (pypdf) → ev-pdf-* (amount, date, zone) | blank → low_quality | corrupt → extraction_failed
    image_agent.py      SVG backend (title/desc/red-zone geometry) → ev-image-* (damage_present, zone, severity); png/jpg → low_quality check + "unsupported backend" state
    contract_agent.py   BM25 over clauses (+ bge-small if time) → ev-contract-c-0x ; policy facts → ev-policy-*
    consistency_agent.py cross-modal checks → consistency{status, issues}
    fraud_agent.py      weighted signals citing evidence ids → fraud{score, signals}
    arbiter.py          EvidenceStore ONLY → Decision (ADR-001 rules)
    letter_writer.py    template letter (+ optional LLM wording, validated)
  citations.py          3-level validator
  orchestrator.py       static graph, specialists in a thread pool, every failure → explicit state, JSONL trace
  llm.py                optional (Ollama via LiteLLM); VERICLAIM_OFFLINE=1 disables it
  cli.py                python -m vericlaim run <claim.json> | eval --split dev|test
ui/app.py               Streamlit: claim → specialist outputs → EvidenceStore → decision + citations → letter → review queue → metrics tab
scripts/generate_cases.py, scripts/run_eval.py
eval/metrics.py, eval/perturb.py, eval/report.py
tests/                  test_contracts, test_reference_cases, test_perturbations, test_blind_arbiter, test_citations, unit tests
results/                example-decision.json, metrics.json, eval-report.md, test-split.sha256
docs/                   PLAN.md, CHECKPOINTS.md, ADR.md, LIMITATIONS.md
```

**Contracts (frozen in Sprint 0; a change needs both A and B to agree):**

- `Evidence`: `evidence_id` (`^ev-[a-z0-9-]+$`), `source_type ∈ {form,image,pdf,audio,contract}`, `source_ref`, `claim`, `confidence`, `attributes`. Kept compatible with `contracts/evidence-store.schema.json` (enforced by a test).
- `AgentResult`: `agent, status ∈ {ok, low_quality, extraction_failed, invalid_input, error}, evidences, errors, latency_ms`.
- `Decision`: `claim_id, decision, route, fraud_score, fraud_risk, fraud_signals, eligible_amount_eur, citations, confidence, needs_human_review, error_states, explanation`. Same shape as `RESULTS_EXPECTATIONS.md`.
- Citations mix `ev-…` ids and clause ids `C-0x`. A clause id is valid only if the clause exists in the contract **and** its `ev-contract-c-0x` evidence is in the store.

**Blind arbiter:** `arbitrate(store) -> Decision`. The test renames the attachments and monkeypatches file reads to raise, then expects the same decision.

**Citation validator:**

1. *Existence*: every cited id is in the store or the contract.
2. *Support*: numbers and dates in the explanation match the cited evidence attributes, and the decision type has its required evidence.
3. *Relevance*: the clause was retrieved for this claim and its type fits the decision.

If a check fails: regenerate (max 2), then the `citation_invalid` state and human_review. A mock LLM that invents an id proves this path.

**Deterministic vs probabilistic:** orchestration, decision order, thresholds, amounts and citation checks are code. Retrieval ranking and optional LLM wording are probabilistic.

---

## 6. Validation & metrics

**Tests:**

- unit tests (dates, regexes, chunking, signals)
- contract test against the JSON schema
- the 4 reference cases (decision, route, risk, required clauses ⊆ citations, 1550 €)
- perturbations: drop attachment, shift date, inflate amount, blank or corrupt PDF, unsupported ext, malformed JSON, LLM down, mock LLM inventing a citation
- blind arbiter
- `eval --split dev` runs end to end

All tests run in CI with `VERICLAIM_OFFLINE=1`.

**Metrics (`results/metrics.json` + `results/eval-report.md`, on the TEST split):**

- decision accuracy and per-route precision/recall with confusion matrix
- abstention rate
- **invalid-citation rate = 0 %**
- fraud precision/recall/F1 with confusion matrix and score histogram, plus FP/FN examples
- document field exact-match (amount, date, zone) and image zone/severity accuracy vs generator labels
- citation existence %, plus a support % from a manual audit of 10 decisions
- latency mean/p95 per claim and per agent
- failure rate per agent
- perturbation robustness % per type
- cost: €0 offline; tokens × provider price if the LLM is used

**Honesty rules:** tune on dev only, run test once per release candidate, never say "fraud". The wording is "risk signals → fraud review". Limits go in `docs/LIMITATIONS.md`.

---

## 7. Git workflow

```text
BendaoudHamza/Hackathon_src  (upstream, central)  ← branch team-e30, pushed by A after each sprint gate
          ▲  git push upstream team-e30
ismailsoud/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge  (origin, fork)  ← team-e30 = integration branch
          ▲  Pull Requests (CI green; the other member glances at it when awake)
feat/<sprint>-<topic> branches
```

**B one-time setup:**

```powershell
git clone https://github.com/ismailsoud/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git
cd HackShield-Graduate-Hackathon-2026-Data-AI-Challenge
git checkout team-e30
git remote add upstream https://github.com/BendaoudHamza/Hackathon_src.git
```

**Loop (both):**

```powershell
git checkout team-e30 ; git pull
git checkout -b feat/s1-document-agent
# small commits: "feat(document): amount/date regex [S1]"
pytest -q
git push -u origin feat/s1-document-agent
# open the PR in the browser:
# https://github.com/ismailsoud/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/compare/team-e30...feat/s1-document-agent
# CHECK "base repository" = ismailsoud/... (GitHub defaults fork PRs to the PARENT repo)
```

- Edit only your own modules. `schemas.py` changes need agreement from both, posted in the team chat.
- Merge with squash once CI is green. Don't wait for a review at 2 am; the sprint gate is the real validation.

**Sprint gate → central push (A only):**

- [ ] CI green on `origin/team-e30`; the 4 reference tests pass (plus perturbations and blind test from S2)
- [ ] `results/example-decision.json` (and `metrics.json` from S2) regenerated from this commit
- [ ] B confirms the README run steps work on their machine
- [ ] no `.env`, tokens, datasets or weights tracked: `git ls-files | Select-String '\.env$|\.pt$|vehide/|kaggle/'` returns nothing
- [ ] both agree in chat → `git push upstream team-e30` (**never `main`**) → `git tag s<N>-validated ; git push origin --tags`

---

## 8. Risks

| Risk | Mitigation |
| --- | --- |
| Running out of time | Sprint 1 already gives a submittable prototype pushed to central at about 23:30. Code freeze at 11:00 Fri. |
| Overfitting the 4 cases | The decision order is justified by the contract clauses; the frozen test split is generated with a different seed |
| Integration conflicts | Contract-first (S0), module ownership, small PRs, CI from S0 |
| LLM unavailable or slow on CPU | Offline mode is the product; the LLM is optional wording with a validated fallback |
| Pushing something forbidden to central | `.gitignore` in S0, `ls-files` scan at every gate, only A pushes upstream |
| Fatigue errors overnight | Sleep block 02:30–07:30; S3 starts by re-running the full test suite |

---

## 9. Demo (5–8 min)

1. Architecture slide with the blind-arbiter boundary.
2. SYN-001: evidence → covered → 1550 € → letter.
3. SYN-003: contradictions → fraud review, with non-accusatory wording.
4. Degraded case live (delete the estimate or upload a corrupt PDF) → explicit state → review queue.
5. Test-split numbers: accuracy, routing, 0 % invalid citations, fraud F1, latency p95, cost €0.
6. Limitations and next steps (VehiDE vision model, audio, LLM arbiter, Supabase/Langfuse).
