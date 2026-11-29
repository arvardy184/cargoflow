"""Recompute the recorded Sprint 3 results and optionally regenerate the trial PDFs."""

import argparse
import hashlib
import io
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

DATA = Path(__file__).with_name("pilot.json")


def measure(case, result):
    elapsed = datetime.fromisoformat(result["savedAt"]) - datetime.fromisoformat(
        result["startedAt"]
    )
    truth = case["groundTruth"]
    observed = result["fields"]
    wrong = [key for key in truth if key != "eta" and truth[key] != observed[key]]
    if datetime.fromisoformat(truth["eta"]) != datetime.fromisoformat(observed["eta"]):
        wrong.append("eta")
    return {"seconds": elapsed.total_seconds(), "wrongFields": wrong}


def compare(cases, include_recovery=False):
    outcomes = defaultdict(list)
    groups = defaultdict(dict)
    for case in cases:
        if case["practice"]:
            continue
        result = case.get("recovered", case["recorded"]) if include_recovery else case["recorded"]
        observation = measure(case, result) if result["status"] == "draft" else None
        mode = case["mode"]
        outcomes[mode].append(observation)
        if observation is not None:
            groups[(case["slot"], case["pair"])][mode] = observation["seconds"]

    summary = {}
    for mode, trials in outcomes.items():
        drafts = [item for item in trials if item is not None]
        wrong = Counter(field for draft in drafts for field in draft["wrongFields"])
        summary[mode] = {
            "attempts": len(trials),
            "drafts": len(drafts),
            "exactDrafts": sum(not draft["wrongFields"] for draft in drafts),
            "fieldsScored": len(drafts) * 5,
            "wrongFields": sum(wrong.values()),
            "errorsByField": dict(wrong),
            "medianSeconds": median(draft["seconds"] for draft in drafts),
        }

    pairs = [
        {
            "slot": slot,
            "pair": pair,
            "manualSeconds": arms["manual"],
            "ocrSeconds": arms["ocr"],
            "ocrSavingsSeconds": round(arms["manual"] - arms["ocr"], 3),
        }
        for (slot, pair), arms in groups.items()
        if len(arms) == 2
    ]
    return {
        **summary,
        "pairs": pairs,
        "ocrFasterPairs": sum(pair["ocrSavingsSeconds"] > 0 for pair in pairs),
        "medianPairedSavingsSeconds": round(median(pair["ocrSavingsSeconds"] for pair in pairs), 3),
    }


def recreate_pdfs(cases, destination):
    repo = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(repo / "apps" / "ai-service"))

    import pymupdf
    from benchmark.generate import render, specimen
    from PIL import Image

    files = {}
    for case in cases:
        index = int(case["id"].split("-")[1])
        fields, _ = specimen(9000 + index, random.Random(1701 + index))
        truth = case["groundTruth"]
        fields.documentNumber = case["documentNumber"]
        fields.shipperName = truth["customer"]
        fields.consigneeName = "Fictional Pilot Receiver"
        fields.containerNumbers = [truth["container"]]
        fields.originPort = truth["origin"]
        fields.destinationPort = truth["destination"]
        fields.documentDate = case["documentDate"]
        fields.estimatedDeliveryAt = truth["eta"]

        _, template = render(fields, case["layoutFamily"], "text")
        with pymupdf.open(stream=template, filetype="pdf") as source:
            pix = source[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if case["rotationDegrees"]:
            image = image.rotate(
                case["rotationDegrees"], resample=Image.Resampling.BICUBIC, fillcolor="white"
            )
        jpeg = io.BytesIO()
        image.save(jpeg, "JPEG", quality=72)
        with pymupdf.open() as scan:
            sheet = scan.new_page(width=520, height=480)
            sheet.insert_image(sheet.rect, stream=jpeg.getvalue())
            if sheet.get_text().strip():
                raise ValueError(f"{case['file']} contains embedded text")
            data = scan.tobytes(no_new_id=True, deflate=True)
        if hashlib.sha256(data).hexdigest() != case["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {case['file']}")
        files[case["file"]] = data

    destination.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (destination / name).write_bytes(data)
    print(f"Verified and wrote {len(files)} raster PDFs to {destination}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, help="Write the 16 verified raster PDFs here")
    args = parser.parse_args()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    cases = data["cases"]
    if args.fixtures is not None:
        recreate_pdfs(cases, args.fixtures)
    print(
        json.dumps(
            {
                "primary": compare(cases),
                "includingWrongAccount": compare(cases, include_recovery=True),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
