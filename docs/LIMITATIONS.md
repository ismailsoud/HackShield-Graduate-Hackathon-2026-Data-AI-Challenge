# Limitations, risks and next steps — team E30

## What is NOT proven by our numbers

- **The data is synthetic.** The reference, dev and test splits come from the organiser cases and from our own generator. The test split uses a different seed and 4 phrasing/format variants never seen in dev, but it shares the scenario families. High test scores therefore measure *consistency with the contract on known scenario families*, not performance on real claims.
- **The image modality in the decision pipeline reads SVG illustrations** (the red damage overlay geometry and the embedded labels). That is a deterministic adapter for synthetic drawings, not computer vision. Real photos go through an optional backend (CLIP / moondream) that we measured on VehiDE (`results/experiments/vision_vehide.json`). It is **not accurate enough to decide**: CLIP gets the damage type right 34 % of the time (vs 25 % majority baseline), YOLO-World localises damage in 28 % of photos, and moondream on CPU fails on 36 % of calls. It can only flag images for review.
- **Fraud labels are scenario labels** (injected contradictions), not real fraud. The tabular experiment on the Kaggle dataset shows what a real fraud signal looks like: ROC-AUC about 0.83, but precision about 0.19 at a 0.5 threshold. Most flagged claims would be honest, which is why a score only routes a claim to a human.
- **The contract is 5 clauses.** Retrieval on 5 clauses is easy. The retrieval experiment uses 30 paraphrased FR/EN queries, but a real policy with cross-references, amendments and negations would need clause-graph handling.

## Known failure modes

- Amount parsing picks the first "total"-like line. A document with several totals (HT/TTC) is handled because "Montant total TTC" is preferred, but other layouts could fail. In that case the document agent reports `extraction_failed` or the citation validator catches an unsupported amount.
- Zone vocabulary is keyword-based (FR/EN). Unknown wording gives "zone undetermined", which is treated as compatible: no false contradiction, but a possible missed one.
- Severity from a drawing is the overlay area ratio; severity from text is a keyword list.
- Scanned PDFs need the `tesseract` binary. Without it they are reported as `low_quality` and sent to human review.
- Audio declarations are not processed (an intake warning is raised).
- The optional LLM rewording is fact-checked (ids, amounts, dates) but not meaning-checked: in our run qwen2.5:3b turned "Sinistre" into "Signal" once. This is why it is off by default.

## Operational limits

- Latency: about 10–30 ms per claim offline (CPU). The optional local LLM adds about 20 s per claim on CPU (qwen2.5:3b) (see `results/experiments/llm_explanations.json`).
- Cost: €0 per claim; no external API. A hosted LLM would add token costs. Tokens per claim are measured in the LLM experiment.
- No persistence besides JSON files (`results/runs/`, `results/reviews.jsonl`). No authentication on the demo portal.

## Ethics and safety

- The system never states that a claim is fraudulent. It only routes to a human fraud review (C-04: "a fraud signal is not, by itself, proof of fraud").
- Missing evidence never raises the fraud score; it routes to human review (C-03).
- All letters are drafts that a claims handler must validate.

## Next steps (ordered by value)

1. Fine-tune a damage detector (YOLO-seg) on VehiDE on a GPU and replace the SVG adapter for real photos; measure mAP and zone accuracy.
2. Turn the arbiter into a "rules + LLM" comparison: an LLM arbiter under the same citation validator, benchmarked against the rules on the test split.
3. Tabular fraud prior (LightGBM) as one more weighted signal, calibrated and with a fairness check (no age/sex features).
4. Audio declaration agent (Whisper) feeding `ev-audio-*` evidences.
5. Supabase persistence and Langfuse tracing; a FastAPI service around the orchestrator.
