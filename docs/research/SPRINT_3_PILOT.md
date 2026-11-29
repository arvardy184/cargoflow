# Sprint 3 · Operator pilot

Reviewing baseline OCR was faster in all five matched pairs recorded under the assigned accounts, with a **median saving of 29.5 seconds per pair**. The six manual drafts had two incorrect fields out of 30. The five OCR-reviewed drafts matched all 25 scored fields. A sixth OCR draft was verified separately after an account mix-up.

## Method

The 29 November 2026 follow-up ran against the local demo at `1fbdcc5` with the `label-parser-v1` baseline. Each of two operator slots received one untimed practice bill per workflow, followed by three measured pairs. The pairs covered two straight scans with different layout families and one scan tilted +4°. Within a pair, the layout and tilt were matched and the values were distinct. The workflow order was reversed across slots for each pair. All 16 PDFs were synthetic one-page raster scans. The earlier exploratory round showed mixed timing by pair and surfaced confusion around the manual form's port suggestions. The follow-up explained free-text route entry before timing began.

The manual workflow used **New shipment**. The OCR workflow used **Documents**, page evidence, any operator corrections, approval and **Create draft**. Timing started at **Mulai ukur**, before opening the PDF, and ended when the first draft was saved. The score compares the creation snapshot with the PDF for five values. Customer, container, origin and destination are compared as exact text. ETA is compared as an instant, with the printed WIB offset taken into account. Practice and number-entry time are outside the timing and accuracy summaries.

## Recorded results

| Workflow      | Drafts recorded | Median seconds per draft | Incorrect fields | Drafts with all five fields correct |
| ------------- | --------------: | -----------------------: | ---------------: | ----------------------------------: |
| Manual entry  |             6/6 |                     51.8 |             2/30 |                                 4/6 |
| Review of OCR |             5/6 |                     26.1 |             0/25 |                                 5/5 |

| Slot | Pair       | Manual (s) | OCR (s) | OCR saving (s) |
| ---: | ---------- | ---------: | ------: | -------------: |
|    1 | Straight 1 |       55.6 |    26.1 |           29.5 |
|    1 | Straight 2 |       73.0 |    32.3 |           40.8 |
|    1 | Tilted +4° |       58.7 |    25.8 |           32.9 |
|    2 | Straight 1 |       39.2 |       — |              — |
|    2 | Straight 2 |       31.1 |    15.9 |           15.2 |
|    2 | Tilted +4° |       47.9 |    34.3 |           13.7 |

The manual errors were on different drafts. **Origin** changed from `Port Fern` to `Port Vern`. The **ETA date** changed from 31 December to 13 December. Pair savings use unrounded durations. The per-workflow medians use all drafts the tracker accepted. The paired median uses only the five pairs with both durations.

For slot 2's first pair, the tracker recorded an account mismatch. The PDF hash and the original shipment creation audit link the trial to draft `CF-2026-00051`, saved under slot 1's account within the recorded trial window. The original draft matched all five fields and took 22.3 seconds. Including that draft separately gives **6/6 pairs faster with OCR**, a median matched saving of **23.2 seconds**, and **0/30 incorrect OCR fields**. The primary counts preserve the original account requirement. [Per-trial data and recovery](results/sprint3/pilot.json)

## Interpretation

These results support the speed and accuracy of human-reviewed baseline OCR in this demo. The study used synthetic scans and two slots. The identity of the people operating the slots was not independently verified. The tracker also recorded no accepted practice drafts for slot 2. Real-document performance and consistency across distinct operators remain open. Sprint 2's deskew threshold and default were evaluated separately. [Deskew evaluation](https://github.com/arvardy184/cargoflow/pull/2)

## Reproduce

From the repository root, use Python 3.11 or later to recompute the paired timings and field errors from the recorded draft snapshots.

```bash
python docs/research/results/sprint3/reproduce.py
```

To regenerate the 16 PDFs, use the frozen AI service dependencies on Linux or WSL. The original run used Python 3.12.16, Pillow 12.3.0, PyMuPDF 1.27.2.3 and English Tesseract 5.5.0. The generator checks every regenerated PDF against its recorded SHA-256.

```bash
cd apps/ai-service
uv sync --frozen
uv run --frozen python ../../docs/research/results/sprint3/reproduce.py --fixtures generated/sprint3
```

For a fresh operator run, use the [local setup](../../README.md#local-setup) with an isolated demo database. Create separate operations accounts and register the synthetic container numbers from the case data. Verify the active account and provide the practice fixtures before timing. For each measured trial, start the timer before showing the PDF and read the first draft creation timestamp and values from the shipment and its audit. Keep account deviations and failed drafts visible in the report.
