"""Render the frozen, balanced Sprint 2 corpus without changing the Sprint 1 generator."""

import argparse
import hashlib
import io
import itertools
import json
import random
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image

from benchmark.generate import TEMPLATES, specimen
from cargo_ai.schema import Fields

VERSION = "fictional-bol-v2.0"
SEED = 62711
RASTER_MEDIA = ("png", "jpeg", "scan-pdf")
ANGLES = (-4, 0, 5)


@dataclass(frozen=True)
class Layout:
    name: str
    split: str
    order: tuple[int, ...]
    label_set: int
    font: str
    margin: int
    top: int
    spacing: int


LAYOUTS = (
    Layout("breakwater", "development", (0, 7, 8, 1, 2, 3, 4, 5, 6), 0, "helv", 44, 96, 31),
    Layout("sound", "development", (3, 4, 0, 1, 2, 5, 6, 7, 8), 1, "tiro", 56, 89, 32),
    Layout("harbor", "heldout", (7, 0, 5, 6, 3, 4, 1, 2, 8), 2, "tiro", 36, 91, 29),
    Layout("estuary", "heldout", (2, 1, 0, 3, 4, 8, 7, 6, 5), 1, "hebo", 60, 99, 34),
)


def render(fields: Fields, layout: Layout, media: str, angle: int) -> tuple[str, bytes]:
    rows = (
        fields.documentNumber,
        fields.shipperName,
        fields.consigneeName,
        fields.originPort,
        fields.destinationPort,
        ", ".join(fields.containerNumbers),
        f"{fields.grossWeight} {fields.weightUnit}",
        fields.documentDate,
        fields.estimatedDeliveryAt,
    )
    with pymupdf.open() as doc:
        page = doc.new_page(width=540, height=460)
        page.insert_text((layout.margin, 52), f"{layout.name.title()} Freight", fontsize=18)
        page.draw_line((layout.margin, 63), (485, 63), color=(0.65, 0.65, 0.65))
        for slot, field in enumerate(layout.order):
            value = rows[field]
            if value is not None:
                label = TEMPLATES[layout.label_set][field]
                page.insert_text(
                    (layout.margin, layout.top + slot * layout.spacing),
                    f"{label}: {value}",
                    fontsize=13,
                    fontname=layout.font,
                )
        page.insert_text((layout.margin, 422), "Synthetic bill of lading", fontsize=10)
        if media == "text":
            return "pdf", doc.tobytes(no_new_id=True)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    if angle:
        image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
    out = io.BytesIO()
    if media == "jpeg":
        image.save(out, "JPEG", quality=72)
        return "jpeg", out.getvalue()
    image.save(out, "PNG")
    if media == "scan-pdf":
        with pymupdf.open() as scan:
            page = scan.new_page(width=540, height=460)
            page.insert_image(page.rect, stream=out.getvalue())
            return "pdf", scan.tobytes(no_new_id=True, deflate=True)
    return "png", out.getvalue()


def generate(out: Path) -> None:
    rng = random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for layout in LAYOUTS:
        conditions = list(itertools.product(RASTER_MEDIA, ANGLES, (False, True)))
        conditions += [("text", 0, present) for present in (False, True)]
        rng.shuffle(conditions)
        for media, angle, eta_present in conditions:
            index = 1000 + len(records)
            fields, _ = specimen(index, rng)
            fields.estimatedDeliveryAt = (
                f"2031-07-{rng.randint(1, 28):02d}T{rng.randrange(24):02d}"
                f":{rng.randrange(0, 60, 5):02d}:00Z"
                if eta_present
                else None
            )
            ext, data = render(fields, layout, media, angle)
            name = f"bill-{index}.{ext}"
            (out / name).write_bytes(data)
            records.append(
                {
                    "file": name,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "family": layout.name,
                    "split": layout.split,
                    "media": media,
                    "angleDegrees": angle,
                    "etaPresent": eta_present,
                    "gold": fields.model_dump(),
                }
            )
    (out / "manifest.json").write_text(
        json.dumps({"version": VERSION, "seed": SEED, "records": records}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("generated/sprint2"))
    generate(cli.parse_args().out)
