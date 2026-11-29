import io
import random
import shutil

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from benchmark.generate import render, specimen
from cargo_ai.api import app
from cargo_ai.parser import normalize, read_pages
from cargo_ai.pipeline import extract
from cargo_ai.schema import Line


def bill():
    return specimen(0, random.Random(10))[0]


def test_normalize_preserves_punctuation():
    assert normalize("  B/L\u00a0  No:  １２  ") == "B/L No: 12"


def test_text_pdf_preserves_evidence_missing_eta_and_invalid_code():
    gold = bill()
    result = extract(render(gold, 0, "text")[1], "application/pdf")
    assert result.fields == gold
    assert len(result.fields.containerNumbers) == 2
    assert result.fields.estimatedDeliveryAt is None
    assert result.evidence["documentNumber"] == [
        Line(page=1, text="B/L No: FBL-0000", method="embedded")
    ]
    assert result.preview.startswith("/9j/")


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract required")
@pytest.mark.parametrize(
    "media,mime", [("png", "image/png"), ("jpeg", "image/jpeg"), ("scan-pdf", "application/pdf")]
)
def test_ocr_documents(media, mime):
    result = extract(render(bill(), 0, media)[1], mime)
    assert result.fields.documentNumber == bill().documentNumber
    line = result.evidence["documentNumber"][0]
    assert line.method == "ocr" and 0 <= line.ocrConfidence <= 100


def test_mixed_pdf_reads_second_page():
    first = render(bill(), 0, "text")[1]
    with pymupdf.open(stream=first, filetype="pdf") as doc:
        doc.new_page().insert_text((50, 50), "ETA: 2032-03-10T12:00:00Z")
        result = extract(doc.tobytes(), "application/pdf")
    assert result.evidence["estimatedDeliveryAt"][0].page == 2


def test_bounds():
    with pymupdf.open() as doc:
        for _ in range(6):
            doc.new_page()
        with pytest.raises(ValueError):
            read_pages(doc.tobytes(), "application/pdf")
    stream = io.BytesIO()
    Image.new("1", (8001, 1)).save(stream, "PNG")
    with pytest.raises(ValueError):
        read_pages(stream.getvalue(), "image/png")


def test_internal_http_auth_schema_and_malformed(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_TOKEN", "x" * 32)
    with TestClient(app) as client:
        headers = {"Content-Type": "application/pdf"}
        data = render(bill(), 0, "text")[1]
        assert client.post("/internal/extract", headers=headers, content=data).status_code == 401
        headers["Authorization"] = "Bearer " + "x" * 32
        assert (
            client.post("/internal/extract", headers=headers, content=b"%PDF-invalid").status_code
            == 422
        )
        res = client.post("/internal/extract", headers=headers, content=data)
        assert res.status_code == 200, res.text
        assert res.json()["fields"] == bill().model_dump()
        res = client.post("/internal/extract?mode=mock", headers=headers, content=data)
        assert res.json()["model"] == "offline-null-fixture"
        assert res.json()["fields"]["shipperName"] is None


def test_explicit_missing_value_is_null():
    from cargo_ai.parser import baseline

    fields, evidence, _ = baseline([Line(page=1, text="ETA: N/A", method="embedded")])
    assert fields.estimatedDeliveryAt is None and not evidence
