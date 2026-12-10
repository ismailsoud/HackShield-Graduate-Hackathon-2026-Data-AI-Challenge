# Architecture Decision Records — team E30

Short records of the choices that shape VeriClaim. Each one: context → decision → consequence.

## ADR-001 — Decision order of the arbiter

**Context.** The 4 reference cases contain traps. SYN-004 attaches an estimate dated *before* the incident with a different amount; a naive fraud score flags it, yet it must be declined as excluded with low risk. SYN-002's only photo shows *no* damage; it must go to human review, not fraud review.

**Decision.** The arbiter (`vericlaim/arbiter.py`) applies a fixed order derived from the contract clauses:

1. **intake**: invalid file / unknown policy / unsupported or missing attachment → `invalid_input` → human review;
2. **eligibility**: incident outside the policy period (C-01), incident type named by a retrieved exclusion clause (C-02), or required coverage absent → `not_covered`, automatic;
3. **evidence sufficiency (C-03)**: description + an image showing damage + a readable repair document are required, otherwise human review (missing evidence never proves fraud);
4. **consistency / fraud (C-04)**: high risk or a material contradiction → fraud review (never "fraud");
5. **ambiguity**: medium risk, minor inconsistencies, low confidence or any degraded agent state → human review;
6. **covered (C-01 + C-05)**: eligible amount = min(estimate, declared) − deductible.

**Consequence.** Fraud is not scored for excluded / out-of-period claims (no indemnity at stake); signals are still listed as `info`. The order is justified by the contract, and checked on generated cases it was not written from.

## ADR-002 — Offline-first, deterministic core

**Context.** No GPU, 16 GB RAM, 5 h build. The brief forbids an LLM from deciding which control steps run.

**Decision.** Coordinator, decision rules, thresholds, amounts and citation checks are plain Python. Models are optional, pluggable and measured (`experiments/`):

| Part | Default | Optional (env var) |
| --- | --- | --- |
| Contract retrieval | BM25 (`rank_bm25`) | dense / hybrid RRF / reranker (`VERICLAIM_RETRIEVER`, `VERICLAIM_RERANK`) |
| Image | SVG reader (geometry + labels) | CLIP zero-shot on photos (`VERICLAIM_VISION=clip`) |
| Explanation wording | template | local LLM via Ollama + LiteLLM (`VERICLAIM_LLM=1`) |

**Consequence.** `VERICLAIM_OFFLINE=1` runs everything in milliseconds with no network: CI and the tests use it. A model that is down is a logged fallback, not a crash.

## ADR-003 — Evidence ids and the citation contract

- Evidence ids follow `ev-<source>-<subject>` (`ev-form-incident-date`, `ev-pdf-estimate-amount`, `ev-image-<file-stem>`, `ev-policy-deductible`, `ev-contract-c-03`).
- Decisions cite evidence ids **and** clause ids (`C-03`). A clause id is valid only if the clause exists in the contract **and** retrieval surfaced it (its `ev-contract-c-xx` is in the store). The arbiter therefore only knows the contract through the EvidenceStore.
- The citation validator (`vericlaim/citations.py`) checks existence (L1), support of every amount and date in the explanation (L2) and clause relevance for the decision type (L3). A failure means the decision is rejected: the claim goes to human review with the `citation_invalid` state, which stays visible.

## ADR-004 — Fraud signals, weights and thresholds (tuned on dev only)

Score = noisy-OR of signal weights `1 − Π(1 − wᵢ)`; risk `high ≥ 0.5`, `medium ≥ 0.25`.

| Signal | Weight | Evidence cited |
| --- | ---: | --- |
| estimate dated before incident | 0.45 | `ev-pdf-estimate-date`, `ev-form-incident-date` |
| declared / estimate amount ratio ≥ 3 | 0.45 | `ev-form-declared-amount`, `ev-pdf-estimate-amount` |
| amount ratio ≥ 1.5 | 0.25 | same |
| zone mismatch (description / image / estimate) | 0.30 | form + image + pdf |
| severity mismatch (declared severe, observed minor/moderate) | 0.30 | form + image |
| late declaration (> 30 days) | 0.10 | `ev-form-declared-at` |
| incident ≤ 15 days after policy start | 0.10 | `ev-policy-period` |

Dev-split tuning (30 cases), recorded honestly:
- *severity mismatch* raised 0.15 → 0.30, because C-04 lists description-vs-damage contradictions as material;
- signals with weight < 0.15 no longer make a claim "ambiguous" on their own; they are reported as information on a covered decision (late declaration is not a contract rule);
- the arbiter cited the declared amount when it was lower than the estimate. The citation validator caught this: 2 dev decisions were rejected (L2: amount not supported).

The weak 0.10 weights are backed by the Kaggle tabular experiment (`results/experiments/fraud_tabular.json`): claims filed 8–15 days after policy start show about 2.4× the base fraud rate, with small n.

## ADR-005 — Evaluation protocol

- `reference` = the 4 organiser cases; `dev` = 30 generated cases (seed 1) used for tuning; `test` = 80 generated cases (seed 2), frozen by SHA-256 (`results/test-split.sha256`) before tuning and run once. It includes 4 variants that never appear in dev: HT/TTC estimates, English labels, dd/mm/yyyy dates and images without a zone caption.
- Labels follow the contract, not the system. Two families are deliberately hard: a severity-only contradiction, and a late declaration that is labelled covered.
