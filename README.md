# VeriClaim Hackathon — Team E30 prototype

> **Team E30**: `ismailsoud`, `KkiRri-Socket`. The organiser's original instructions follow below the separator.
> Synthetic data only. No API key needed: everything runs locally and offline.

## Quick start (Windows PowerShell or bash, Python ≥ 3.10)

```powershell
pip install -e ".[dev,ui]"
$env:VERICLAIM_OFFLINE = "1"                      # bash: export VERICLAIM_OFFLINE=1
python -m pytest -q                               # 44 tests (if a global pytest plugin crashes: $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
python -m vericlaim run data/synthetic-dataset/claims.json --quiet   # the 4 evaluator cases
python -m vericlaim run data/sample-claim/claim.json                 # full JSON decision
python -m vericlaim eval --split test             # -> results/metrics-test.json, results/eval-report-test.md
streamlit run ui/app.py                           # demo portal: claim -> evidence -> decision -> letter -> review queue
```

Outputs per claim go to `results/runs/<claim>.decision.json`, `.evidence-store.json` (validates against `contracts/evidence-store.schema.json`) and `.trace.jsonl` (latency and status per step). A sample decision is in [results/example-decision.json](results/example-decision.json).

## Architecture

```text
claim.json ─► intake (invalid_input) ─► ┌ form agent      → ev-form-*
                                        ├ document agent  → ev-pdf-*     (txt/PDF, pypdf; low_quality / extraction_failed)
                                        ├ image agent     → ev-image-*   (SVG reader; optional CLIP / moondream / YOLO for photos)
                                        └ contract agent  → ev-policy-*, ev-contract-c-0x (BM25 retrieval over clauses)
                    parallel, coordinator = plain code    │
                                                          ▼
                                   EvidenceStore (Pydantic, JSON-schema compatible)
                                                          │
                         fraud + consistency auditor (explainable signals citing evidence ids)
                                                          │
                     BLIND arbiter: reads the EvidenceStore only (ADR-001 decision order)
                                                          │
             citation validator: L1 existence · L2 support (amounts/dates) · L3 relevance → else citation_invalid
                                                          │
                     optional local-LLM rewording (re-validated, max 2 retries) → draft letter
```

Code map: `vericlaim/agents/*` (specialists), `vericlaim/arbiter.py`, `vericlaim/citations.py`, `vericlaim/orchestrator.py`, `vericlaim/schemas.py`, `vericlaim/bench/*` (generator, perturbations, evaluation), `ui/app.py`, `experiments/*`, `notebooks/train_yolo_vehide_colab.ipynb`.
Technical choices: [docs/ADR.md](docs/ADR.md) · Limits: [docs/LIMITATIONS.md](docs/LIMITATIONS.md) · Plan: [docs/PLAN.md](docs/PLAN.md) · Status: [docs/CHECKPOINTS.md](docs/CHECKPOINTS.md).

**Deterministic vs probabilistic.** Orchestration, decision order, thresholds, amounts and citation checks are deterministic code. Retrieval ranking, extraction confidences and the optional models (dense retrieval, CLIP/moondream/YOLO, LLM wording) are probabilistic, and none of them can decide alone.

## Results (all numbers reproducible with the commands above)

| Split | n | End-to-end* | Decision | Route | Required clauses cited | Invalid citations | Fraud-review F1 | Latency p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| reference (organiser) | 4 | 1.00 | 1.00 | 1.00 | 1.00 | 0 % | 1.00 | 9 ms |
| dev (tuning, seed 1) | 30 | 1.00 | 1.00 | 1.00 | 1.00 | 0 % | 1.00 | 37 ms |
| **test (frozen, seed 2, run after tuning)** | 80 | **1.00** | 1.00 | 1.00 | 1.00 | **0 %** | 1.00 | 30 ms |

\*decision + route + required clauses all correct. Test: 37 cases use formats never seen in dev (HT/TTC estimates, English labels, dd/mm/yyyy, images without a zone caption). Extraction exact-match: amount 1.00, date 1.00, damage present 1.00, image zone 0.855. Abstention (human or fraud review) rate: 64 %. Cost: €0 per claim.

**How to read the 100 %.** We wrote both the rules and the generator, so these splits show the system is consistent with the contract on known scenario families. They do not show real-world accuracy. Dev tuning moved from 0.80 to 1.00 end-to-end; ADR-004 lists each change. A blind split written by the teammate without reading the code is in `data/blind/` (results in `results/eval-report-blind.md` once run). The experiments below use **real public data** and give non-perfect numbers.

| Experiment (`results/experiments/`) | Finding |
| --- | --- |
| Tabular fraud, Kaggle `vehicle-claim-fraud-detection` (15 420 claims, 6 % fraud) | LightGBM ROC-AUC 0.83, PR-AUC 0.25 (logistic baseline 0.79 / 0.14). At threshold 0.5: precision **0.19**, recall 0.48, so 81 % of flagged claims are honest. That supports "a score routes to a human, never decides". A claim 8–15 days after policy start shows 2.4× the base fraud rate, which supports our weak 0.10 weight. |
| Local LLM wording, `qwen2.5:3b` via Ollama (16 claims) | 100 % of rewrites passed the citation validator; 20 s/claim mean on CPU, about 400 tokens. Found 1 meaning drift ("Sinistre" → "Signal") that no validator catches, and a validator gap (a rewrite dropping all references would have passed), now fixed and tested. LLM stays **off** by default. |
| Contract retrieval, 30 paraphrased FR/EN queries | recall@1 / MRR: BM25 0.67 / 0.80 · bge-small 0.73 / 0.83 · e5-small 0.67 / 0.81 · hybrid BM25+e5 (RRF) 0.77 / 0.85 · **hybrid + bge-reranker 0.87 / 0.91** (321 ms/query). In the pipeline, hybrid+rerank gives the same 100 % as BM25 on dev but p95 2.2 s vs 37 ms, so **BM25 stays the default** (queries are built from claim facts); the reranker is kept for free-text use. |
| Vision on VehiDE photos (120 val images, 7 damage classes, majority-class baseline 0.25) | quality gate passes 100 % of real photos; **CLIP** zero-shot: damage recall 0.72, type top-1 0.34 / top-3 0.63, 0.46 s; **moondream** (Ollama, CPU): 9/25 calls failed (timeout / HTTP 500), type acc 0.13, 33 s; **YOLO-World** zero-shot: localisation hit rate (IoU ≥ 0.3) 0.28, 0.3 s. Zero-shot is **not reliable enough to decide**, so photos can only flag a claim for review and fine-tuning (Colab notebook) is required. |
| YOLO fine-tuned on VehiDE (Colab GPU) | `notebooks/train_yolo_vehide_colab.ipynb` → `yolo_vehide_colab.json` |

## Error states (all covered by tests)

| State | Triggered by (test) |
| --- | --- |
| `invalid_input` | malformed JSON, unknown policy, `.exe` attachment, missing file (`tests/test_perturbations.py`) |
| `low_quality` | blank PDF (no text layer), 16×16 image |
| `extraction_failed` | corrupt PDF, document agent crash |
| `citation_invalid` | invented id, non-existent clause, unretrieved clause, unsupported amount, LLM hallucination (`tests/test_traceability.py`) |
| `needs_human_review` | every non-automatic route |

## Datasets and licences

Organiser synthetic data (repo); our generated cases (`data/generated/`, synthetic, MIT-style reuse); **VehiDE** (Kaggle, Apache-2.0, downloaded locally to `data/raw/`, not committed); **Vehicle Insurance Claim Fraud Detection** (Kaggle `shivamb`, CC0, local only). Models: BM25 (`rank_bm25`), `BAAI/bge-small-en-v1.5`, `intfloat/multilingual-e5-small`, `BAAI/bge-reranker-base`, `openai/clip-vit-base-patch32`, `qwen2.5:3b` and `moondream` (Ollama), Ultralytics YOLO.

---

# VeriClaim Hackathon

VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Demarrage rapide

1. Lire [BRIEF.md](BRIEF.md), puis choisir un niveau d'ambition.
2. Prendre connaissance du contrat [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Executer la chaine sur [data/sample-claim](data/sample-claim/).
4. Mesurer le resultat avec [EVALUATION.md](EVALUATION.md).
5. Pour noter les equipes, suivre [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Completer [SUBMISSION.md](SUBMISSION.md) avant la soutenance.
7. Pour le workflow des branches et les acces directs, suivre [COLLABORATION.md](COLLABORATION.md).
8. Pour les resultats et metriques a fournir, suivre [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## Travail demande aux equipes

Construire un prototype qui transforme un dossier de sinistre automobile en decision exploitable et verifiable.

Le prototype doit au minimum :

- recevoir et valider un dossier de sinistre ;
- analyser au moins deux modalites, par exemple formulaire + image ou formulaire + document ;
- produire des conclusions structurees dans l'EvidenceStore ;
- rechercher les clauses pertinentes du contrat et citer les preuves utilisees ;
- calculer un score de risque de fraude avec des signaux explicables ;
- prendre une decision ou orienter le dossier vers une revue humaine ;
- gerer au moins un fichier manquant, une information contradictoire ou une sortie invalide ;
- fournir une demonstration, des tests et des mesures ;
- documenter les choix techniques, les limites, la latence et le cout estime.

Les equipes peuvent choisir le niveau de base, intermediaire ou avance decrit dans [BRIEF.md](BRIEF.md). Elles doivent privilegier une chaine complete et mesuree plutot qu'une couverture superficielle de toutes les modalites.

## Dataset principal recommande

Le projet recommande **VehiDE** pour l'analyse des dommages automobiles. Il contient environ 13 945 photos haute resolution et plus de 32 000 instances annotees. La page du dataset indique une licence Apache 2.0. Les instructions de telechargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md).

Les images ne sont pas incluses dans GitHub en raison de leur taille ; chaque equipe les telecharge localement.

Le pack de cas synthetiques inclut aussi des declarations, polices, clauses de contrat et resultats attendus pour tester le flux complet : [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).



## Principes non negociables

- Les donnees de demonstration sont synthetiques : ne jamais deposer de donnees personnelles reelles.
- L'arbitre ne lit que l'EvidenceStore, jamais les pieces brutes.
- Toute affirmation de decision doit citer un `evidence_id` existant.
- Une sortie invalide doit etre rejetee explicitement et rester observable.
- Les secrets restent dans un fichier `.env` local et ne sont jamais commites.

## Structure

```text
BRIEF.md                 Sujet et objectifs
ARCHITECTURE.md          Architecture cible et flux de demo
DATASETS.md              Donnees autorisees et regles de confidentialite
EVALUATION.md            Mesures et grille de notation
SUBMISSION.md            Checklist de rendu des equipes
EVALUATOR_GUIDE.md       Procedure de notation commune
contracts/               Contrats JSON de l'interface entre agents
data/sample-claim/       Dossier synthetique de demonstration
data/synthetic-dataset/  Cas, polices et contrat synthetiques
data/vehide/             Instructions pour le dataset image principal
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.