# Fictional bill of lading dataset

| Property         | Value                                                                         |
| ---------------- | ----------------------------------------------------------------------------- |
| Version and seed | fictional-bol-v1.1, 41029                                                     |
| Size             | 100 generated one-page bills                                                  |
| Development      | First 60 bills, alternating families 0 and 1                                  |
| Held out         | Last 40 bills, family 2                                                       |
| Media            | Embedded-text PDF, PNG, JPEG, raster PDF, faded PNG, 3° skewed JPEG           |
| Gold labels      | Ten fields per bill, an ordered container list and a separate reference route |
| Provenance       | Seeded generator, PyMuPDF Helvetica, Pillow rendering and transforms          |

Names, ports and bill identifiers are fictional. Containers use a synthetic owner prefix. Every seventh specimen includes two container numbers, every ninth includes an intentional wrong check digit, and every third omits ETA. Every eighth reference booking changes the destination to create a discrepancy while preserving the printed bill and its transcription label. Indices start at zero. A wrong printed check digit is correct transcription ground truth. The business validation pass flags it separately.

Family changes label vocabulary, margin and field order. Family 2 stays outside development. All six media conditions appear in the held-out set. The conditions and index-based omissions are correlated, so comparisons across conditions cannot isolate a causal effect. Bills have no logos, handwriting, stamps, multilingual text or real customer information. The study covers a narrow portion of freight document variability.

The manifest records the filename, SHA-256 digest, template family, media, split, all labels and reference route for each bill. The checked-in development example is specimen 0. Regeneration writes all 100 binaries locally. The PDF generator suppresses random document IDs. Dataset v1.1 applies lossless PDF stream compression to bring raster PDF fixtures inside the product's upload limit. [Manifest](../../apps/ai-service/benchmark/manifest.json) · [Generator](../../apps/ai-service/benchmark/generate.py)

```bash
cd apps/ai-service
uv sync --frozen
uv run --frozen python -m benchmark.generate
cmp generated/manifest.json benchmark/manifest.json
```

The committed manifest was generated with Python 3.12.14 on Linux and the frozen dependency versions. Codec or font changes on another platform can change raster digests. Record a new corpus version if distributing newly rendered bytes.
