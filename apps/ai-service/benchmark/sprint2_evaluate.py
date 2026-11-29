"""Compare OCR on the same verified bytes, with development and holdout runs kept separate."""

import argparse
import hashlib
import json
import mimetypes
import os
import platform
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import pymupdf
from PIL import __version__ as pillow_version

from benchmark.evaluate import metrics
from cargo_ai.deskew import DESKEW_CONFIG
from cargo_ai.parser import LABELS
from cargo_ai.pipeline import extract

BENCHMARK = Path(__file__).parent
ETA = "estimatedDeliveryAt"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_arm(data: bytes, mime: str, *, deskew: bool) -> dict:
    start = time.perf_counter()
    failure = None
    try:
        result = extract(data, mime, deskew=deskew)
    except Exception as error:  # noqa: BLE001 - keep failed samples in the denominators
        result, failure = None, type(error).__name__
    latency = round(time.perf_counter() - start, 6)
    predicted = result.fields.model_dump() if result is not None else None
    evidence = result.evidence.get(ETA, []) if result is not None else []
    return {
        "predicted": predicted,
        "etaEvidence": [line.model_dump() for line in evidence],
        "failure": failure,
        "latencySeconds": latency,
        "route": "REVIEW_REQUIRED" if result is not None else "FAILED",
    }


def explicit_eta(row: dict) -> bool:
    eta = (row["predicted"] or {}).get(ETA)
    if eta is None:
        return not row["etaEvidence"]
    label = LABELS[ETA]
    return any(
        re.fullmatch(rf"(?i:{label})\s*[:#|]\s*{re.escape(eta)}", line["text"]) and line["page"] > 0
        for line in row["etaEvidence"]
    )


def correct(record: dict, arm: str, field: str | None) -> bool:
    predicted = record[arm]["predicted"]
    gold = record["gold"]
    if field is None:
        return predicted == gold
    return predicted is not None and predicted[field] == gold[field]


def paired(records: list[dict], field: str | None) -> dict:
    pairs = [(correct(row, "baseline", field), correct(row, "deskew", field)) for row in records]
    return {
        "baseline": sum(before for before, _ in pairs),
        "deskew": sum(after for _, after in pairs),
        "fixed": pairs.count((False, True)),
        "regressed": pairs.count((True, False)),
    }


def net(pair: dict) -> int:
    return pair["fixed"] - pair["regressed"]


def summarize(records: list[dict]) -> dict:
    by_arm = {}
    for arm in ("baseline", "deskew"):
        rows = [{**row[arm], "media": row["media"], "gold": row["gold"]} for row in records]
        by_arm[arm] = metrics(rows)
        # Sprint 1's allFieldsCorrect uses normalized comparisons. Use strict equality here.
        by_arm[arm]["allFieldsCorrect"] = sum(correct(row, arm, None) for row in records) / len(
            records
        )
        by_arm[arm]["etaEvidenceViolations"] = sum(not explicit_eta(row) for row in rows)

    printed_eta = [row for row in records if row["etaPresent"]]
    skewed_eta = [row for row in printed_eta if row["angleDegrees"] != 0]
    slices = {}
    for dimension in ("media", "angleDegrees", "etaPresent"):
        slices[dimension] = {}
        for value in sorted({row[dimension] for row in records}):
            group = [row for row in records if row[dimension] == value]
            slices[dimension][str(value)] = {
                "count": len(group),
                "etaExact": paired(group, ETA),
                "billExact": paired(group, None),
            }
    return {
        "metrics": by_arm,
        "pairByField": {field: paired(records, field) for field in records[0]["gold"]},
        "pairByBill": paired(records, None),
        "printedEtaExact": {"count": len(printed_eta), **paired(printed_eta, ETA)},
        "skewedPrintedEtaExact": {"count": len(skewed_eta), **paired(skewed_eta, ETA)},
        "slices": slices,
    }


def evaluate(dataset: Path, frozen_manifest: Path, split: str) -> dict:
    frozen = frozen_manifest.read_bytes()
    manifest = json.loads(frozen)
    selected = [record for record in manifest["records"] if record["split"] == split]
    samples = []
    for index, record in enumerate(selected):
        path = dataset / record["file"]
        data = path.read_bytes()
        if sha256(data) != record["sha256"]:
            raise ValueError(f"Rendered document differs from frozen manifest: {path}")
        row = {
            "angleDegrees": 3 if record["media"] == "skew" else 0,
            "etaPresent": record["gold"][ETA] is not None,
            **record,
        }
        # Alternate arm order to distribute warm-cache and drift effects across the two arms.
        for use_deskew in (bool(index % 2), not index % 2):
            arm = "deskew" if use_deskew else "baseline"
            row[arm] = run_arm(data, mimetypes.guess_type(path)[0], deskew=use_deskew)
        samples.append(row)
    return {
        "datasetVersion": manifest["version"],
        "seed": manifest["seed"],
        "manifestSha256": sha256(frozen),
        "split": split,
        "count": len(samples),
        **summarize(samples),
        "samples": samples,
    }


def gates(legacy: dict, new: dict) -> dict:
    checks = {
        "newEtaGainAtLeastTwo": net(new["pairByField"][ETA]) >= 2,
        "newSkewedPrintedEtaGain": net(new["skewedPrintedEtaExact"]) >= 1,
        "newEmbeddedAndAlignedUnchanged": all(
            row["baseline"]["predicted"] == row["deskew"]["predicted"]
            for row in new["samples"]
            if row["angleDegrees"] == 0
        ),
    }
    for name, report in (("legacy", legacy), ("new", new)):
        baseline, deskew = (report["metrics"][arm] for arm in ("baseline", "deskew"))
        checks[name] = {
            "noFieldAccuracyRegression": all(
                net(pair) >= 0 for pair in report["pairByField"].values()
            ),
            "noBillAccuracyRegression": net(report["pairByBill"]) >= 0,
            "noAdditionalHallucinations": (
                deskew["missingFieldHallucinationRate"] <= baseline["missingFieldHallucinationRate"]
            ),
            "noAdditionalFailures": deskew["failureRate"] <= baseline["failureRate"],
            "allSuccessfulExtractionsReviewed": all(
                row["deskew"]["route"] == "REVIEW_REQUIRED"
                for row in report["samples"]
                if row["deskew"]["predicted"] is not None
            ),
            "allEtaExplicitlyGrounded": deskew["etaEvidenceViolations"] == 0,
            "p95AtMost120PercentOfBaseline": (
                deskew["p95LatencySeconds"] <= baseline["p95LatencySeconds"] * 1.20
            ),
        }
    passed = all(
        all(check.values()) if isinstance(check, dict) else check for check in checks.values()
    )
    return {
        "checks": checks,
        "passed": passed,
        "recommendedDefault": "deskew" if passed else "baseline",
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("development", "holdout"))
    cli.add_argument("--generated", type=Path, default=Path("generated"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--revision", required=True, help="Git revision of the evaluated code")
    args = cli.parse_args()
    os.environ["OMP_THREAD_LIMIT"] = "1"
    split = "development" if args.phase == "development" else "heldout"
    new = evaluate(args.generated / "sprint2", BENCHMARK / "sprint2_manifest.json", split)
    report = {
        "timestampUTC": datetime.now(UTC).isoformat(),
        "phase": args.phase,
        "revision": args.revision,
        "config": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pymupdf": pymupdf.VersionBind,
            "pillow": pillow_version,
            "tesseract": subprocess.check_output(
                ["tesseract", "--version"], text=True
            ).splitlines()[0],
            "psm": 6,
            "language": "eng",
            "ocrThreads": 1,
            "armOrder": "alternating baseline-first and deskew-first",
            "timing": "in-process extraction and preview; excludes disk read and worker startup",
            "deskew": DESKEW_CONFIG,
        },
        "new": new,
    }
    if args.phase == "holdout":
        legacy = evaluate(args.generated / "sprint1", BENCHMARK / "manifest.json", split)
        report.update(legacy=legacy, acceptance=gates(legacy, new))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name in ("new", "legacy"):
        if name in report:
            print(name, json.dumps(report[name]["metrics"], indent=2))
    if "acceptance" in report:
        print(json.dumps(report["acceptance"], indent=2))


if __name__ == "__main__":
    main()
