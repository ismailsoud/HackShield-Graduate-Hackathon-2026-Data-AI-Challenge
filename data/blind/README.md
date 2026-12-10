# Blind split (hand-written by M2, never seen by the rule author)

Write 10 claims **from the contract only** (`data/synthetic-dataset/contracts/auto-policy-synthetic.md`), without reading `vericlaim/`:

- `claims.json`: same format as `data/synthetic-dataset/claims.json` (attachment paths relative to this folder, e.g. `files/x.txt`, or `../sample-claim/damage-left-side.svg`)
- `policies.json`: same format as `data/synthetic-dataset/policies.json`
- `labels.json`: list of `{"claim_id", "coverage_decision": covered|not_covered|undetermined, "route": automatic|human_review|fraud_review, "fraud_risk": low|high|unknown, "required_citations": ["C-0x"], "eligible_amount_eur": number|null}`
- attachments in `files/` (write your own .txt estimates and .svg images; copy and edit `data/sample-claim/*.svg` - a red `#dc4b4b` shape = damage)

Try things the generator does not do: other wordings, two estimates, an estimate in a different currency format, a description that contradicts the image in a subtle way, a policy that starts the day before the incident...

Run once: `python -m vericlaim eval --split blind` -> `results/metrics-blind.json`, `results/eval-report-blind.md`. Commit the labels BEFORE running.
