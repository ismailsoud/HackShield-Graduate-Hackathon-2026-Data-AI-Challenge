# Data card — team E30

| Dataset | Source / licence | Size | Used for | In git? |
| --- | --- | --- | --- | --- |
| Organiser synthetic pack | `data/synthetic-dataset`, `data/sample-claim` | 4 claims + 1 demo, 3 SVG, 1 estimate, 5 clauses | reference tests, RAG corpus, demo | yes |
| Generated claims | `vericlaim/bench/generate.py` (ours, synthetic) | dev 30 (seed 1), test 80 (seed 2, SHA-256 in `results/test-split.sha256`) | tuning (dev) / final metrics (test) | yes |
| Blind claims | `data/blind/` (hand-written by M2 from the contract only) | 10 | independent test | yes |
| **VehiDE** | Kaggle `hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection`, **Apache-2.0** (as stated on the page) | 13 945 photos; 11 621 train / 2 324 val images with polygons (`0Train_via_annos.json`, `0Val_via_annos.json`) | vision experiments, YOLO fine-tuning (Colab) | **no** (`data/raw/`, gitignored) |
| Vehicle Insurance Claim Fraud Detection | Kaggle `shivamb/vehicle-claim-fraud-detection`, **CC0** (as stated on the page) | 15 420 rows, 33 columns, 6.0 % `FraudFound_P` | tabular fraud experiment, signal-lift check | **no** |

## VehiDE classes (Vietnamese → our vocabulary)

| VehiDE | Ours | Train regions | Val regions |
| --- | --- | ---: | ---: |
| `tray_son` | scratch | 12 267 | 2 380 |
| `mop_lom` | dent | 4 709 | 972 |
| `rach` | torn part | 4 546 | 963 |
| `mat_bo_phan` | missing part | 2 370 | 448 |
| `be_den` | broken lamp | 2 324 | 458 |
| `thung` | puncture | 2 006 | 417 |
| `vo_kinh` | broken glass | 1 824 | 397 |

Every VehiDE image contains damage. Damage-present can therefore only be measured as recall (no negative images), which is a known limitation of the vision experiment.

## Rules we follow

- No real personal data; all claims, names, plates and amounts are fictional.
- External datasets are downloaded locally (`kaggle datasets download ... -p data/raw/...`) and never committed; tokens stay in `~/.kaggle/`.
- Licences are cited here and in the slides. We do not redistribute the images.
- Demo data (reference) and test data (generated test, blind) are distinct, and the test split was frozen before tuning ended.
