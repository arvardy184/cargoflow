"""Resource-limited Bill of Lading page decoding and line-level evidence."""

import base64
import csv
import io
import re
import subprocess
import unicodedata

import pymupdf
from PIL import Image, ImageOps

from .deskew import DESKEW_CONFIG, deskew_image
from .schema import Fields, Line

MAX_BYTES = 2 * 1024 * 1024
MAX_PAGES = 5
MAX_EDGE = 8000
MAX_PIXELS = 8_000_000
MAX_LINES = 600
MIME = {
    "application/pdf": b"%PDF-",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def check_size(width: float, height: float) -> None:
    if min(width, height) <= 0 or max(width, height) > MAX_EDGE or width * height > MAX_PIXELS:
        raise ValueError("Page dimensions exceed limit")


def ocr(image: Image.Image, page: int, *, deskew: bool = False) -> list[Line]:
    source = io.BytesIO()
    gray = ImageOps.autocontrast(ImageOps.grayscale(image))
    prepared = deskew_image(gray, max_edge=MAX_EDGE, max_pixels=MAX_PIXELS) if deskew else gray
    if prepared is gray:
        gray.save(source, "PNG")
    else:
        prepared.save(source, "PNG", compress_level=DESKEW_CONFIG["rotatedPngCompression"])
    raw = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
        input=source.getvalue(),
        capture_output=True,
        timeout=8,
        check=True,
    ).stdout.decode("utf8")
    groups: dict[tuple[str, ...], list[tuple[str, float]]] = {}
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] == "5" and row["text"].strip():
            key = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
            groups.setdefault(key, []).append((row["text"], float(row["conf"])))
    lines = []
    for words in groups.values():
        text = normalize(" ".join(w for w, _ in words))
        if text:
            lines.append(
                Line(
                    page=page,
                    method="ocr",
                    text=text,
                    ocrConfidence=round(sum(c for _, c in words) / len(words), 2),
                )
            )
    return lines


def thumbnail(image: Image.Image) -> str:
    small = image.copy()
    small.thumbnail((760, 960))
    out = io.BytesIO()
    small.convert("RGB").save(out, "JPEG", quality=70)
    return base64.b64encode(out.getvalue()).decode("ascii")


def render(page: pymupdf.Page, scale: float) -> Image.Image:
    check_size(page.rect.width * scale, page.rect.height * scale)
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False
    )
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def read_pages(data: bytes, mime: str, *, deskew: bool = False) -> tuple[list[Line], int, str]:
    if len(data) > MAX_BYTES or mime not in MIME or not data.startswith(MIME[mime]):
        raise ValueError("Unsupported signature or file size")
    if mime != "application/pdf":
        with Image.open(io.BytesIO(data)) as img:
            check_size(*img.size)
            if getattr(img, "n_frames", 1) != 1:
                raise ValueError("Animated images are unsupported")
            img = ImageOps.exif_transpose(img)
            lines = ocr(img, 1, deskew=deskew)
            preview = thumbnail(img)
            pages = 1
    else:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
                raise ValueError("Unsupported PDF")
            lines, preview, pages = [], "", len(doc)
            for n, page in enumerate(doc, 1):
                check_size(page.rect.width, page.rect.height)
                embedded = page.get_text("text", sort=True)
                if len(embedded) > 50_000:
                    raise ValueError("Too much text")
                if n == 1:
                    preview = thumbnail(render(page, min(1.3, 960 / max(page.rect))))
                if embedded.strip():
                    lines.extend(
                        Line(page=n, method="embedded", text=line)
                        for raw in embedded.splitlines()
                        if (line := normalize(raw))
                    )
                else:
                    lines.extend(ocr(render(page, 2), n, deskew=deskew))
    if len(lines) > MAX_LINES or sum(len(line.text) for line in lines) > 48_000:
        raise ValueError("Too much text")
    return lines, pages, preview


LABELS = {
    "documentNumber": r"(?:b/?l|bill of lading|document)\s*(?:no\.?|number|#)",
    "shipperName": r"(?:shipper|consignor)(?: name)?",
    "consigneeName": r"consignee(?: name)?",
    "originPort": r"(?:port of loading|origin(?: port)?)",
    "destinationPort": r"(?:port of discharge|destination(?: port)?)",
    "containerNumbers": r"containers?(?: numbers?| nos?\.?)?",
    "grossWeight": r"gross weight",
    "documentDate": r"(?:document date|date of issue|issue date)",
    "estimatedDeliveryAt": r"(?:eta|estimated delivery(?: at)?|estimated arrival)",
}


def baseline(lines: list[Line]) -> tuple[Fields, dict[str, list[Line]], list[str]]:

    values = {key: None for key in Fields.model_fields}
    values["containerNumbers"] = []
    evidence: dict[str, list[Line]] = {}
    warnings = []
    for line in lines:
        for key, label in LABELS.items():
            match = re.fullmatch(rf"{label}\s*[:#|]\s*(.{{1,200}})", line.text, re.IGNORECASE)
            if not match:
                continue
            raw = match[1].strip()
            if raw.casefold() in {"n/a", "none", "unknown", "not provided", "-", "—"}:
                continue
            if key == "containerNumbers":
                for token in re.split(r"[,;/]\s*|\s+(?=[A-Z]{3}[UJZ])", raw):
                    token = token.strip().upper()
                    if token and token not in values[key]:
                        values[key].append(token)
            elif key == "grossWeight":
                match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-zA-Z]+)", raw)
                if not match:
                    warnings.append("Unrecognized gross weight expression")
                    continue
                if values[key] is not None:
                    warnings.append("Repeated gross weight")
                    continue
                values[key], values["weightUnit"] = match[1], match[2].upper()
                evidence["weightUnit"] = [line]
            elif values[key] is None:
                values[key] = raw
            elif values[key] != raw:
                warnings.append(f"Conflicting values for {key}")
            evidence.setdefault(key, []).append(line)
    return Fields.model_validate(values), evidence, warnings
