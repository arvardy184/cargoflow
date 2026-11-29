# CargoFlow document intelligence

## Research question

Can an operator turn a fictional bill of lading into a valid CargoFlow draft without retyping the bill or giving an extraction model write access to shipment records? An incorrect container assignment blocks the next booking for that container. An invented ETA changes the overdue dashboard. Both errors have consequences beyond the review screen.

## Hypotheses and alternatives

1. Embedded text plus a label parser should recover most fields on digital bills. OCR should introduce character-level errors on skewed scans. We compared six media conditions on one unseen layout family.
2. Format and registry checks should catch some transcription errors. A plausible company name can still pass a format check. We applied the operational date, weight, route and ISO 6346 rules to frozen predictions.
3. A language model might recover meaning across more varied labels. This remains an open hypothesis. A structured-output adapter, source grounding and an offline fixture exercise the integration. A paid comparison needs an authorized provider run.

Manual entry is an appropriate control for a pilot. A layout-specific form parser could use boxes for stronger positional evidence. A trained layout model would require more diverse annotated pages. The implemented baseline needs an English OCR installation and no model training.

## Experiment and findings

The generator wrote labels before drawing 100 bills. The evaluation used 40 bills from a held-out template family. It scored 392 of 400 fields exactly and 32 of 40 bills perfectly. Six skewed JPEGs corrupted the ETA. Two scans changed a consignee suffix from “8” to “&”. All eight affected bills contained values in every expected field. Completeness alone would have missed every one of these errors.

The review rules flagged 11 bills for field issues and identified the five injected route discrepancies in their reference bookings. One incorrect extraction passed every field rule. Every successfully processed bill entered human review. Reviewer accuracy and time savings remain unmeasured. [Dataset card](DATASET_CARD.md) · [Full evaluation and error breakdown](EVALUATION_REPORT.md)

## Security and research limits

An operator sees their own uploads. Administrators can review across operators. The API stores private bytes, invokes a bounded internal parser and checks every approval and draft command. Provider input consists of normalized document lines. Source labels and literal evidence constrain candidate values. Plausible false text and deliberate mislabelling still require a human to examine the bill. An OCR score describes recognition of a line of text and supplies no calibrated field-correctness probability. [Architecture and threat boundaries](AI_ARCHITECTURE.md)

All layouts, names, container identifiers and booking references are generated for this experiment. English labels, one-page synthetic layouts and repeated patterns limit generalization to handwritten, multilingual and unseen real freight documents. One family in the test split gives a narrow estimate of transfer.

## Proposed pilot

With a consenting operations team, sample redacted bills across carriers, languages, layouts and scan devices. Reserve entire sources and later dates for evaluation. Have two reviewers independently transcribe critical fields, adjudicate disagreements and record review time. Compare manual entry with assisted review in a randomized crossover design. Track wrong-party and wrong-container assignments separately from harmless formatting differences. Run in shadow mode, measure review time and residual errors, and agree on field-specific acceptance thresholds before considering any automatic approval.

The synthetic follow-up pilot measured both workflows using the local demo. [Sprint 3 pilot results and reproduction](SPRINT_3_PILOT.md)
