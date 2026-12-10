# VeriClaim — Team E30 Checkpoints & Tasks (live status)

> Plan: [PLAN.md](PLAN.md) · Decisions: [ADR.md](ADR.md) · Limits: [LIMITATIONS.md](LIMITATIONS.md). Times are Moroccan time. Deadline **Fri Dec 11 12:00**.
> **M1** = `ismailsoud` (machine 1, automated build, integrator) · **M2** = `KkiRri-Socket` (machine 2)
> Branch flow: work on `feat/m2-<topic>` → push to the fork → open a PR into `team-e30` (base repository = **ismailsoud/…**). M1 merges, re-runs the tests and pushes `team-e30` to the central repo.

## Status

| CP | Content | Status |
| --- | --- | --- |
| S0 | skeleton, schemas, contract tests, CI, .gitignore | ✅ done (M1) |
| S1 | intake · form/document/image/contract agents · fraud+consistency · blind arbiter · 3-level citation validator · letter · orchestrator · CLI | ✅ done (M1), reference 4/4 |
| S2 | generator (dev 30 / test 80, SHA-256), eval bench, 10 perturbations, blind-arbiter + mock-LLM tests (43 tests) | ✅ done (M1) |
| S2 | test split run once: 80/80, 0 % invalid citations | ✅ `results/eval-report-test.md` |
| S3 | Streamlit portal (claim, EvidenceStore, decision, review queue, metrics) | ✅ `ui/app.py` |
| EXP | fraud tabular (Kaggle) · LLM explanations (qwen2.5:3b) · retrieval (BM25/dense/hybrid/rerank) · vision on VehiDE (CLIP/moondream/YOLO-World) | ✅ done (M1), `results/experiments/` + README |
| COLAB | YOLO fine-tuned on VehiDE: `notebooks/train_yolo_vehide_colab.ipynb` (T4, ~60–90 min) → `models/vehide-yolo.pt` + `results/experiments/yolo_vehide_colab.json` | ☐ M1 runs it in Colab |
| ⬆ | push to central `BendaoudHamza/Hackathon_src` | ❌ **403**: `ismailsoud` has no write access → accept the organiser's invitation |
| M2 | blind split, citation audit, fresh-clone check, slides, demo video | ☐ see below |

## M2 tasks (separate files, so there are no merge conflicts with M1)

| ID | Task | Output file | Done when |
| --- | --- | --- | --- |
| M2.1 | `git pull`, `pip install -e ".[dev,ui]"`, `python -m pytest -q` (if a pytest plugin crashes: `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`) | — | 43 passed on M2 |
| M2.2 | **Blind split**: write 10 cases from the contract only, *without reading `vericlaim/`* (instructions in `data/blind/README.md`). Commit the labels, then run `python -m vericlaim eval --split blind` once | `data/blind/*`, `results/*-blind.*` | Pushed. This is our only test not written by the rule author |
| M2.3 | **Citation-support audit**: pick 10 random decisions in `results/runs/` (after `python -m vericlaim run data/generated/test/claims.json --quiet`). For each citation, check that the evidence text really supports the sentence. Note any failure | `docs/AUDIT.md` (table: claim, citation, supports? y/n, comment) | % supported reported |
| M2.4 | **Fresh-clone check** of the README "Team E30" section: follow it word for word on M2, report anything that fails | comment in the PR | All commands work |
| M2.5 | **Slides** (6–7): problem · architecture (blind arbiter boundary) · demo SYN-001 / SYN-003 / degraded · numbers (test + blind + experiments) · limitations | `docs/slides.pdf` or a link in `docs/SLIDES.md` | Ready by 10:00 Fri |
| M2.6 | **Backup demo video** (2–3 min) of `streamlit run ui/app.py`: SYN-001 → SYN-003 → perturbation `corrupt_pdf` | link in `docs/SLIDES.md` | Recorded |

## Gate before each central push (M1)

- [ ] `python -m pytest -q` green on M1 after merging M2's branch
- [ ] `python -m vericlaim eval --split reference` = 4/4
- [ ] `git ls-files` scan: no `.env`, tokens, `data/raw`, model weights
- [ ] `git push upstream team-e30` (never `main`), then tag

## Morning (Fri 09:00 – 11:30): no new features

- [ ] fresh pull on both machines, tests green
- [ ] rehearsal < 8 min with the 5 SUBMISSION questions
- [ ] final central push ≤ 11:30, check the branch on github.com
