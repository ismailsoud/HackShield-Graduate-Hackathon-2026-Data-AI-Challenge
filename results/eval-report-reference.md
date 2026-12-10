# Evaluation report - split `reference` (n=4)

| Metric | Value |
| --- | ---: |
| decision_accuracy | 1.0 |
| route_accuracy | 1.0 |
| required_clause_recall | 1.0 |
| end_to_end_accuracy | 1.0 |
| risk_accuracy_3class | 1.0 |
| abstention_rate | 0.5 |
| invalid_citation_rate | 0.0 |
| eligible_amount_exact | None |
| expected_state_detected | None |
| cost_eur_per_claim | 0.0 |
| latency mean / p95 (ms) | 6.1 / 8.7 |

## Route confusion (rows = expected, cols = predicted)

| expected \ predicted | automatic | human_review | fraud_review |
| --- | ---: | ---: | ---: |
| automatic | 2 | 0 | 0 |
| human_review | 0 | 1 | 0 |
| fraud_review | 0 | 0 | 1 |

## Per-route precision / recall

| route | precision | recall | F1 |
| --- | ---: | ---: | ---: |
| automatic | 1.0 | 1.0 | 1.0 |
| human_review | 1.0 | 1.0 | 1.0 |
| fraud_review | 1.0 | 1.0 | 1.0 |

**Fraud review (binary)**: precision 1.0, recall 1.0, F1 1.0 (TP 1, FP 0, FN 0)

Fraud score histogram: 0.0: 3, 0.7: 1

## Extraction

| field | accuracy | n |
| --- | ---: | ---: |
| estimate_amount_exact | None | 0 |
| estimate_date_exact | None | 0 |
| image_damage_present | None | 0 |
| image_zone | None | 0 |

## Latency per step (ms)

| step | mean | p95 |
| --- | ---: | ---: |
| intake | 0.67 | 0.95 |
| form | 0.49 | 1.13 |
| document | 2.31 | 3.78 |
| image | 2.88 | 4.26 |
| contract | 1.91 | 2.45 |
| fraud | 0.18 | 0.23 |
| arbiter | 0.64 | 0.73 |
| citations | 0 | 0 |

## End-to-end accuracy by scenario

| scenario | correct |
| --- | ---: |
| CLM-SYN-001 | 1/1 |
| CLM-SYN-002 | 1/1 |
| CLM-SYN-003 | 1/1 |
| CLM-SYN-004 | 1/1 |
