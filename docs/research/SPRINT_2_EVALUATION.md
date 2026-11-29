# Sprint 2 · Deskew evaluation

Sprint 2 began from Sprint 1 at `0205ef3`. PR #2 now targets `main`, which includes the Sprint 1 merge. The [one-page scope](SPRINT_2_SCOPE.md) sets the acceptance rules. The hypothesis is that correcting small rotations before OCR reduces ETA transcription errors. [Sprint 1 PR](https://github.com/arvardy184/cargoflow/pull/1) · [Tesseract preprocessing guide](https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html#rotation--deskewing)

## Protocol

- Re-ran the unmodified Sprint 1 parser before changing it. The regenerated manifest matched the committed manifest byte for byte. The run reproduced 392/400 exact fields, 34/40 exact ETAs and 32/40 fully correct bills. Mean and p95 were 175.3 and 236.1 ms on this machine. [Pre-change run](results/sprint2/legacy-baseline-before.json)
- Froze the 80-record v2.0 corpus at `49b3bbb`. The two development and two holdout layout families use distinct geometry, label ordering and typography. Within each family, PNG, JPEG and scan PDF each cover −4°, 0° and +5° with ETA present and absent, plus two embedded-text controls. Timestamp contents vary with the fixed seed. Each arm processes identical bytes verified against the frozen manifest. [Frozen manifest](../../apps/ai-service/benchmark/sprint2_manifest.json)
- Compared the unchanged OCR path with deskew on the 40 development bills. The selected candidate used coarse 1° steps with 0.5° refinement and the same lossless PNG encoding used in the second trial. All three trials produced 389/400 exact fields for deskew versus 367/400 for baseline, and 32/40 exact ETAs versus 25/40. The final trial had the smallest observed p95 overhead, 227.3 ms versus 193.6 ms (+17.4%). Froze the candidate at `c99a06b` before running either paired holdout. [Initial trial](results/sprint2/development-initial.json) · [Compression trial](results/sprint2/development-compression.json) · [Selected trial](results/sprint2/development.json)
- Both arms use English Tesseract 5.5.0 (`tesseract-ocr` `5.5.0-1+b1`, `tesseract-ocr-eng` `1:4.1.0-2`), PSM 6, one OCR thread, Python 3.12.16, Pillow 12.3.0 and PyMuPDF 1.27.2.3 on Debian 13 Linux x86-64. Each pair alternates which arm runs first. Latency covers in-process extraction and the original preview. HTTP, worker startup, database operations and reviewer time fall outside the timing boundary.

Deskew estimates the angle on a grayscale image bounded to 384 pixels on its longest edge. It rotates the OCR input only when the estimated correction is at least 1°, less than 6°, and raises the horizontal projection score by at least 8%. The rotated canvas must fit the existing dimension and pixel limits. The original preview, parsing rules and page-labelled evidence shape are preserved. The holdouts cover isolated synthetic conditions with single-column layouts. Reviewer correction time and post-review accuracy were outside this experiment.

## Holdout results

| Metric                                              | Sprint 1 regression set, baseline → deskew | Sprint 2 holdout, baseline → deskew |
| --------------------------------------------------- | ------------------------------------------ | ----------------------------------- |
| Exact fields                                        | 392/400 → 398/400                          | 367/400 → 392/400                   |
| ETA exact, all bills                                | 34/40 → 40/40                              | 26/40 → 34/40                       |
| ETA exact, printed ETA only                         | 20/26 → 26/26                              | 6/20 → 14/20                        |
| ETA exact, skewed with a printed ETA                | 0/6 → 6/6                                  | 0/12 → 8/12                         |
| Every field exact                                   | 32/40 → 38/40                              | 16/40 → 33/40                       |
| Populated predictions among absent fields           | 0/14 → 0/14                                | 0/20 → 0/20                         |
| Extraction failures                                 | 0/40 → 0/40                                | 0/40 → 0/40                         |
| Routed to review                                    | 40/40 → 40/40                              | 40/40 → 40/40                       |
| Extracted ETAs missing explicit page/label evidence | 0 → 0                                      | 0 → 0                               |
| Mean latency                                        | 162.2 → 177.0 ms                           | 174.2 → 199.9 ms                    |
| p95 latency                                         | 204.3 → 229.1 ms (+12.1%)                  | 224.1 → 248.3 ms (+10.8%)           |

| Field             | Sprint 1 exact bills, baseline → deskew | Sprint 2 exact bills, baseline → deskew |
| ----------------- | --------------------------------------- | --------------------------------------- |
| Document number   | 40 → 40                                 | 36 → 40                                 |
| Shipper           | 40 → 40                                 | 39 → 40                                 |
| Consignee         | 38 → 38                                 | **40 → 38**                             |
| Origin port       | 40 → 40                                 | 40 → 40                                 |
| Destination port  | 40 → 40                                 | 40 → 40                                 |
| Container numbers | 40 → 40                                 | 28 → 40                                 |
| Gross weight      | 40 → 40                                 | 39 → 40                                 |
| Weight unit       | 40 → 40                                 | 40 → 40                                 |
| Document date     | 40 → 40                                 | 39 → 40                                 |
| ETA               | 34 → 40                                 | 26 → 34                                 |

**Decision.** Keep baseline as the default. Deskew passed every rule except per-field accuracy on the new holdout. Two +5° bills from the Harbor family gained consignee errors. In `bill-1046.jpeg`, the suffix `1` became `|`. In `bill-1050.png`, `5` became `5S`. On the legacy set, deskew recovered all six skewed-JPEG ETA errors and both existing consignee errors persisted. The candidate and its thresholds are frozen for this report. [Paired predictions, exact counts, evidence, latency, slices and gate results](results/sprint2/holdout.json)

For a local experiment, set `AI_OCR_PREPROCESSING=deskew-v1` in the FastAPI service environment and restart it. The response keeps `mode=baseline` and records `model=label-parser-v1-deskew-v1`. Unset the variable to run the Sprint 1 path. A separate comparison with an LLM provider requires approval for API usage and budget.

## Verification

- 18 Python tests passed, including OCR with present and absent ETA, page evidence, preview preservation, canvas limits and worker configuration. A live FastAPI comparison on development fixture `bill-1001.jpeg` recovered the printed ETA with page 1 OCR evidence and the same preview as baseline. Ruff lint and formatting passed.
- 98 API and 57 web unit tests, 73 MySQL integration tests and 3 Playwright tests passed. The browser workflow used FastAPI and a disposable, seeded MySQL 8.4 database `cargoflow_sprint2_test`. It exercised extraction, correction, approval and single-draft creation. Lint, type checking and both production builds passed.

## Reproduce

Use Linux or WSL2 with uv and English Tesseract. Tesseract or decoder build differences can change OCR predictions or rendered hashes. The paired evaluator stops on a hash mismatch against the frozen manifest.

```bash
cd apps/ai-service
uv sync --frozen
uv run --frozen python -m benchmark.generate --out generated/sprint1
cmp generated/sprint1/manifest.json benchmark/manifest.json
uv run --frozen python -m benchmark.sprint2_generate
cmp generated/sprint2/manifest.json benchmark/sprint2_manifest.json
uv run --frozen python -m benchmark.sprint2_evaluate development \
  --revision "$(git rev-parse HEAD)" --out generated/sprint2-development.json
uv run --frozen python -m benchmark.sprint2_evaluate holdout \
  --revision "$(git rev-parse HEAD)" --out generated/sprint2-holdout.json
uv run --frozen pytest -q
```

The unchanged Sprint 1 command is `uv run --frozen python -m benchmark.evaluate --dataset generated/sprint1 --out generated/sprint1-baseline.json`. To reproduce the recorded pre-change run, use commit `0205ef3` with the same environment.

For the browser flow, point `DATABASE_URL` and `TEST_DATABASE_URL` at a disposable MySQL schema ending in `_test`. Run `pnpm test:integration` first. It applies the migration. Seed the disposable database with `pnpm --filter @cargoflow/api db:seed`, build with `pnpm build`, and start the extraction service as described in the [README](../../README.md#run-document-extraction). With the same `AI_SERVICE_TOKEN` in the service and test environment, run `pnpm test:e2e` against the local stack. Install Playwright Chromium once if needed.
