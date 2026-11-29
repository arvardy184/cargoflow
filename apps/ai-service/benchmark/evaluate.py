"""Measure extraction separately from a mandatory human review policy."""

import argparse
import hashlib
import json
import math
import mimetypes
import os
import platform
import statistics
import subprocess
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pymupdf

from cargo_ai.pipeline import extract


def norm(value):
    if isinstance(value, list):
        return sorted(norm(item) for item in value)
    return " ".join(value.casefold().split()) if isinstance(value, str) else value


def ratio(n, d):
    return round(n / d, 5) if d else None


def metrics(rows):
    exact, normalized, errors = Counter(), Counter(), Counter()
    tp = fp = fn = absent = hallucinations = complete = perfect = failures = 0
    accepted = incorrect_accepted = reviewed = total_fields = 0
    for row in rows:
        predicted, gold = row["predicted"], row["gold"]
        failures += predicted is None
        total_fields += len(gold)
        reviewed += row["route"] == "REVIEW_REQUIRED"
        accepted += row["route"] == "APPROVED"
        all_present = all_exact = predicted is not None
        for k, expected in gold.items():
            value = predicted.get(k) if predicted is not None else None
            equal = predicted is not None and value == expected
            same = predicted is not None and norm(value) == norm(expected)
            exact[k] += equal
            normalized[k] += same
            all_exact &= same
            if expected and not value:
                all_present = False
            if not expected:
                absent += 1
                hallucinations += bool(value)
            if not same:
                errors[f"{row['media']}/{k}"] += 1

            def tokens(v):
                return Counter(norm(x) for x in (v if isinstance(v, list) else [v]) if x)

            got, want = tokens(value), tokens(expected)
            tp += sum((got & want).values())
            fp += sum((got - want).values())
            fn += sum((want - got).values())
        complete += all_present
        perfect += all_exact
        incorrect_accepted += row["route"] == "APPROVED" and not all_exact
    n = len(rows)
    lat = sorted(row["latencySeconds"] for row in rows)
    return {
        "exactByField": {k: ratio(v, n) for k, v in exact.items()},
        "normalizedByField": {k: ratio(v, n) for k, v in normalized.items()},
        "exactMatch": ratio(sum(exact.values()), total_fields),
        "normalizedAccuracy": ratio(sum(normalized.values()), total_fields),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "documentCompleteness": ratio(complete, n),
        "allFieldsCorrect": ratio(perfect, n),
        "missingFieldHallucinationRate": ratio(hallucinations, absent),
        "missingFieldOpportunities": absent,
        "humanReviewRate": ratio(reviewed, n),
        "incorrectAutoAcceptanceRate": ratio(incorrect_accepted, n),
        "autoAcceptedCount": accepted,
        "failureRate": ratio(failures, n),
        "meanLatencySeconds": round(statistics.mean(lat), 4),
        "p95LatencySeconds": round(lat[math.ceil(0.95 * n) - 1], 4),
        "costPerDocumentUSD": None,
        "errorsByMediaAndField": dict(errors),
    }


def run(dataset: Path, out: Path, mode: str):
    manifest = json.loads((dataset / "manifest.json").read_text())
    rows = []
    os.environ["OMP_THREAD_LIMIT"] = "1"
    for rec in manifest["records"]:
        if rec["split"] != "heldout":
            continue
        path = dataset / rec["file"]
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == rec["sha256"]
        start = time.perf_counter()
        try:
            result = extract(data, mimetypes.guess_type(path)[0], mode)
            predicted = result.fields.model_dump()
        except Exception as error:  # noqa: BLE001 - each failed sample remains in the denominator
            predicted = None
            failure = type(error).__name__
        rows.append(
            {
                **rec,
                "predicted": predicted,
                "failure": None if predicted else failure,
                "latencySeconds": round(time.perf_counter() - start, 5),
                "route": "REVIEW_REQUIRED" if predicted else "FAILED",
            }
        )
    report = {
        "timestampUTC": datetime.now(UTC).isoformat(),
        "datasetVersion": manifest["version"],
        "seed": manifest["seed"],
        "sampleCount": len(rows),
        "split": "heldout",
        "method": mode,
        "provider": "configured-chat-completions" if mode == "llm" else "local",
        "model": os.environ["LLM_MODEL"] if mode == "llm" else "label-parser-v1",
        "config": {
            "python": platform.python_version(),
            "pymupdf": pymupdf.VersionBind,
            "tesseract": subprocess.check_output(
                ["tesseract", "--version"], text=True
            ).splitlines()[0],
            "psm": 6,
            "language": "eng",
            "ocrThreads": 1,
            "routing": "mandatory-human-review",
        },
        "metrics": metrics(rows),
        "samples": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["metrics"], indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--dataset", type=Path, default=Path("generated"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=["baseline", "llm"], default="baseline")
    args = cli.parse_args()
    run(args.dataset, args.out, args.mode)
