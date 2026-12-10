# Evaluation report - split `dev` (n=30)

| Metric | Value |
| --- | ---: |
| decision_accuracy | 1.0 |
| route_accuracy | 1.0 |
| required_clause_recall | 1.0 |
| end_to_end_accuracy | 1.0 |
| risk_accuracy_3class | 1.0 |
| abstention_rate | 0.533 |
| invalid_citation_rate | 0.0 |
| eligible_amount_exact | 1.0 |
| expected_state_detected | 1.0 |
| cost_eur_per_claim | 0.0 |
| latency mean / p95 (ms) | 13.2 / 36.8 |

## Route confusion (rows = expected, cols = predicted)

| expected \ predicted | automatic | human_review | fraud_review |
| --- | ---: | ---: | ---: |
| automatic | 14 | 0 | 0 |
| human_review | 0 | 8 | 0 |
| fraud_review | 0 | 0 | 8 |

## Per-route precision / recall

| route | precision | recall | F1 |
| --- | ---: | ---: | ---: |
| automatic | 1.0 | 1.0 | 1.0 |
| human_review | 1.0 | 1.0 | 1.0 |
| fraud_review | 1.0 | 1.0 | 1.0 |

**Fraud review (binary)**: precision 1.0, recall 1.0, F1 1.0 (TP 8, FP 0, FN 0)

Fraud score histogram: 0.0: 19, 0.1: 3, 0.3: 3, 0.4: 4, 0.5: 1

## Extraction

| field | accuracy | n |
| --- | ---: | ---: |
| estimate_amount_exact | 1.0 | 26 |
| estimate_date_exact | 1.0 | 26 |
| image_damage_present | 1.0 | 29 |
| image_zone | 1.0 | 28 |

## Latency per step (ms)

| step | mean | p95 |
| --- | ---: | ---: |
| intake | 0.74 | 0.93 |
| form | 0.22 | 0.49 |
| document | 9.07 | 20.89 |
| image | 5.02 | 11.62 |
| contract | 2.05 | 2.71 |
| fraud | 0.17 | 0.24 |
| arbiter | 0.78 | 1.13 |
| citations | 0 | 0 |

Non-ok status rate per agent: document 0.067, intake 0.067, contract 0.033

## End-to-end accuracy by scenario

| scenario | correct |
| --- | ---: |
| amount_inflated | 1/1 |
| blank_pdf | 2/2 |
| clean_covered | 5/5 |
| coverage_absent | 1/1 |
| date_and_amount | 1/1 |
| estimate_before_incident | 3/3 |
| image_no_damage | 1/1 |
| late_declaration | 3/3 |
| mechanical_failure | 2/2 |
| missing_estimate | 2/2 |
| missing_image | 1/1 |
| out_of_period | 3/3 |
| severity_only_mismatch | 1/1 |
| unknown_policy | 1/1 |
| unsupported_file | 1/1 |
| zone_mismatch | 2/2 |
