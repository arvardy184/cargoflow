# Held-out evaluation

On the 40 held-out bills, the deterministic parser recovered **392 of 400 fields exactly (98.0%)**. **32 of 40 bills (80%)** had every field correct. All 40 passed through mandatory human review routing. No operator transcription, correction time or post-review accuracy was measured.

| Metric                                          |                    Observed |
| ----------------------------------------------- | --------------------------: |
| Field exact match / normalized accuracy         |               98.0% / 98.0% |
| Micro precision / recall / F1 on present values | 0.97959 / 0.97959 / 0.97959 |
| Documents with all expected fields populated    |                       40/40 |
| Documents entirely correct                      |                       32/40 |
| Hallucinations on missing fields                |                        0/14 |
| Processing failures                             |                        0/40 |
| Routed to review                                |                       40/40 |
| Incorrect automatic acceptances / all documents |                        0/40 |
| Automatic acceptances                           |                           0 |
| Mean / p95 parser latency                       |         0.2267 s / 0.3173 s |
| Cost per document                               |     Unmetered local compute |

The run completed on 2026-11-28 at 16:59:56 UTC using dataset `fictional-bol-v1.1`, seed 41029, Python 3.12.14, PyMuPDF 1.27.2.3 and English Tesseract 5.5.0. It used one OCR thread, PSM 6 and `label-parser-v1`. Latency covers page decoding through the structured result and preview. Network, process startup, database writes and reviewer time are outside this measurement. [Raw predictions, timings and configuration](results/baseline.json) · [Offline dashboard](results/dashboard.html)

## Scoring

Exact match compares serialized scalar values and the ordered container list. Normalization case-folds and collapses whitespace and sorts list values. Micro precision, recall and F1 count nonempty scalar values and individual list entries per field and document, including repeated list entries by multiplicity. A failure remains in the field-accuracy denominator. Completeness checks presence for each nonempty golden field. Missing-field hallucination divides populated predictions for absent fields by all absent gold fields. P95 uses the nearest-rank observation. The incorrect-auto-acceptance rate uses all documents as its denominator. Precision conditional on auto-acceptance is undefined in this run.

## Error analysis and validation

Eight fields accounted for all errors. ETA matched on 34/40 bills (85%). On all six skewed JPEGs, OCR inserted spaces or extra characters in the timestamp. Consignee matched on 38/40 bills (95%). A PNG and a scan PDF both changed the suffix “8” to “&”. All other fields matched on 40/40, including the printed invalid check digits.

Running the actual NestJS field rules on the predictions flagged 11 bills. The route check found all five injected destination discrepancies. One incorrect extraction passed the field checks. The other mistaken name appeared on a bill with an independent validation issue. Validation left extraction accuracy at 98%. Registry match and active-container concurrency are exercised in application integration tests. [Per-document validation results](results/validation.json)

During the initial run seven raster PDFs exceeded the 2 MiB input limit and correctly failed. A development fixture reproduced the issue. Dataset v1.1 uses lossless compression for those PDFs. The eight OCR errors above remain in the results. No held-out-specific parser corrections were applied. The repeated error patterns and small, single-family held-out sample limit inference about other layouts.

## Reproduce

From the repository root with pnpm dependencies installed and Tesseract English available:

```bash
cd apps/ai-service
uv sync --frozen
uv run --frozen python -m benchmark.generate
uv run --frozen python -m benchmark.evaluate --out ../../docs/research/results/baseline.json
uv run --frozen python -m benchmark.dashboard ../../docs/research/results/baseline.json ../../docs/research/results/dashboard.html
cd ../..
pnpm --filter @cargoflow/api exec ts-node research/validate-benchmark.ts ../../docs/research/results/baseline.json ../../docs/research/results/validation.json
```

A real provider comparison is pending. No external model was called for this report. With authorization for provider use, set `LLM_ENDPOINT` to a full HTTPS Chat Completions endpoint, `LLM_MODEL` to an exact model version and `LLM_API_KEY` in the AI process. Run the evaluator with `--mode llm --out ../../docs/research/results/llm.json`. The benchmark CLI supports baseline and real-provider modes. The offline mock is confined to integration testing.
