"""Deterministic, fictional B/L corpus. Labels are created before rendering."""

import argparse
import hashlib
import io
import json
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageEnhance

from cargo_ai.schema import Fields

VERSION = "fictional-bol-v1.1"
SEED = 41029
TEMPLATES = [
    [
        "B/L No",
        "Shipper",
        "Consignee",
        "Origin",
        "Destination",
        "Containers",
        "Gross Weight",
        "Document Date",
        "ETA",
    ],
    [
        "Document Number",
        "Consignor",
        "Consignee Name",
        "Port of Loading",
        "Port of Discharge",
        "Container Nos.",
        "Gross Weight",
        "Issue Date",
        "Estimated arrival",
    ],
    [
        "Bill of Lading Number",
        "Shipper Name",
        "Consignee",
        "Origin Port",
        "Destination Port",
        "Container Numbers",
        "Gross Weight",
        "Date of issue",
        "Estimated delivery",
    ],
]
MEDIA = ["text", "png", "jpeg", "scan-pdf", "faded", "skew"]


def container(serial: int) -> str:
    stem = f"FICU{serial:06d}"
    alphabet = [n for n in range(10, 39) if n % 11]
    values = [int(c) if c.isdigit() else alphabet[ord(c) - 65] for c in stem]
    return stem + str(sum(v * 2**i for i, v in enumerate(values)) % 11 % 10)


def specimen(i: int, rng: random.Random) -> tuple[Fields, dict]:
    codes = [container(100000 + i)]
    if i % 7 == 0:
        codes.append(container(200000 + i))
    if i % 9 == 0:
        codes[0] = codes[0][:-1] + str((int(codes[0][-1]) + 1) % 10)
    origin, dest = rng.sample(["Port Aster", "Port Lumen", "Port Vale", "Port Fern"], 2)
    fields = Fields(
        documentNumber=f"FBL-{i:04d}",
        shipperName=f"Fictional Finch {i % 13}",
        consigneeName=f"Fictional Wren {i % 11}",
        originPort=origin,
        destinationPort=dest,
        containerNumbers=codes,
        grossWeight=str(rng.randint(10, 24000)),
        weightUnit="KG",
        documentDate=f"2031-05-{i % 28 + 1:02d}",
        estimatedDeliveryAt=None if i % 3 == 0 else "2031-07-10T08:00:00Z",
    )
    reference = {"originPort": origin, "destinationPort": "Port Mist" if i % 8 == 0 else dest}
    return fields, reference


def render(fields: Fields, family: int, media: str) -> tuple[str, bytes]:
    rows = [
        fields.documentNumber,
        fields.shipperName,
        fields.consigneeName,
        fields.originPort,
        fields.destinationPort,
        ", ".join(fields.containerNumbers),
        f"{fields.grossWeight} {fields.weightUnit}",
        fields.documentDate,
        fields.estimatedDeliveryAt,
    ]
    labels = TEMPLATES[family]
    order = [list(range(9)), [0, 7, 1, 2, 3, 4, 5, 6, 8], [1, 2, 0, 7, 3, 4, 8, 5, 6]][family]
    with pymupdf.open() as doc:
        page = doc.new_page(width=520, height=480)
        margin = 25 + 9 * family
        page.draw_rect((0, 0, 520, 55), fill=(0.13, 0.22, 0.31))
        page.insert_text(
            (margin, 33), "FICTIONAL FREIGHT  /  BILL OF LADING", color=(1, 1, 1), fontsize=16
        )
        for n, j in enumerate(order):
            if rows[j] is not None:
                page.insert_text((margin, 84 + n * 31), f"{labels[j]}: {rows[j]}", fontsize=12)
        page.insert_text((margin, 445), "Synthetic specimen for CargoFlow research", fontsize=10)
        if media == "text":
            return "pdf", doc.tobytes(no_new_id=True)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if media == "skew":
        image = image.rotate(3, resample=Image.Resampling.BICUBIC, fillcolor="white")
    if media == "faded":
        image = ImageEnhance.Contrast(image).enhance(0.25)
    out = io.BytesIO()
    ext = "jpeg" if media in ("jpeg", "skew") else "png"
    image.save(out, ext, quality=72)
    if media == "scan-pdf":
        with pymupdf.open() as scan:
            page = scan.new_page(width=520, height=480)
            page.insert_image(page.rect, stream=out.getvalue())
            return "pdf", scan.tobytes(no_new_id=True, deflate=True)
    return ext, out.getvalue()


def generate(out: Path, count: int = 100, seed: int = SEED):
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for i in range(count):
        held = i >= count * 0.6
        family = 2 if held else i % 2
        fields, reference = specimen(i, rng)
        media = MEDIA[i % len(MEDIA)]
        ext, data = render(fields, family, media)
        name = f"bill-{i:03d}.{ext}"
        (out / name).write_bytes(data)
        records.append(
            {
                "file": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "family": family,
                "split": "heldout" if held else "development",
                "media": media,
                "gold": fields.model_dump(),
                "reference": reference,
            }
        )
    (out / "manifest.json").write_text(
        json.dumps({"version": VERSION, "seed": seed, "records": records}, indent=2)
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path, default=Path("generated"))
    cli.add_argument("--count", type=int, default=100)
    args = cli.parse_args()
    generate(args.out, args.count)
