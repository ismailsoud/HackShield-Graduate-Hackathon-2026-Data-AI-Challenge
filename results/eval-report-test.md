# Evaluation report - split `test` (n=80)

| Metric | Value |
| --- | ---: |
| decision_accuracy | 1.0 |
| route_accuracy | 1.0 |
| required_clause_recall | 1.0 |
| end_to_end_accuracy | 1.0 |
| risk_accuracy_3class | 1.0 |
| abstention_rate | 0.637 |
| invalid_citation_rate | 0.0 |
| eligible_amount_exact | 1.0 |
| expected_state_detected | 1.0 |
| cost_eur_per_claim | 0.0 |
| latency mean / p95 (ms) | 34.9 / 60.7 |

## Route confusion (rows = expected, cols = predicted)

| expected \ predicted | automatic | human_review | fraud_review |
| --- | ---: | ---: | ---: |
| automatic | 29 | 0 | 0 |
| human_review | 0 | 25 | 0 |
| fraud_review | 0 | 0 | 26 |

## Per-route precision / recall

| route | precision | recall | F1 |
| --- | ---: | ---: | ---: |
| automatic | 1.0 | 1.0 | 1.0 |
| human_review | 1.0 | 1.0 | 1.0 |
| fraud_review | 1.0 | 1.0 | 1.0 |

**Fraud review (binary)**: precision 1.0, recall 1.0, F1 1.0 (TP 26, FP 0, FN 0)

Fraud score histogram: 0.0: 49, 0.1: 5, 0.3: 7, 0.4: 14, 0.5: 2, 0.6: 3

## Extraction

| field | accuracy | n |
| --- | ---: | ---: |
| estimate_amount_exact | 1.0 | 75 |
| estimate_date_exact | 1.0 | 75 |
| image_damage_present | 1.0 | 74 |
| image_zone | 0.855 | 69 |

## Latency per step (ms)

| step | mean | p95 |
| --- | ---: | ---: |
| intake | 4.46 | 11.97 |
| form | 0.75 | 1.48 |
| document | 24.9 | 45.72 |
| image | 12.61 | 40.15 |
| contract | 7.54 | 23.46 |
| fraud | 0.41 | 1.17 |
| arbiter | 2.14 | 7.33 |
| citations | 0 | 0 |

Non-ok status rate per agent: intake 0.113, document 0.025, contract 0.05

## End-to-end accuracy by scenario

| scenario | correct |
| --- | ---: |
| amount_inflated | 7/7 |
| blank_pdf | 2/2 |
| clean_covered | 10/10 |
| coverage_absent | 4/4 |
| date_and_amount | 5/5 |
| estimate_before_incident | 7/7 |
| image_no_damage | 5/5 |
| late_declaration | 5/5 |
| mechanical_failure | 4/4 |
| missing_estimate | 3/3 |
| missing_image | 6/6 |
| out_of_period | 6/6 |
| severity_only_mismatch | 4/4 |
| unknown_policy | 4/4 |
| unsupported_file | 5/5 |
| zone_mismatch | 3/3 |

Seen templates: 1.0 - unseen test-only variants: 1.0 (n=37)
