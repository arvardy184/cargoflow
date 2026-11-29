import random
import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from benchmark.generate import render, specimen
from cargo_ai.api import app
from cargo_ai.deskew import deskew_image
from cargo_ai.pipeline import extract


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract required")
@pytest.mark.parametrize("index", [0, 1])
def test_deskew_preserves_original_preview_and_requires_printed_eta(index):
    gold, _ = specimen(index, random.Random(10))
    data = render(gold, 0, "skew")[1]
    original = extract(data, "image/jpeg")
    candidate = extract(data, "image/jpeg", deskew=True)
    assert candidate.preview == original.preview
    assert candidate.fields.estimatedDeliveryAt == gold.estimatedDeliveryAt
    if gold.estimatedDeliveryAt is None:
        assert "estimatedDeliveryAt" not in candidate.evidence
    else:
        line = candidate.evidence["estimatedDeliveryAt"][0]
        assert line.page == 1
        assert line.method == "ocr"
        assert line.text == f"ETA: {gold.estimatedDeliveryAt}"


def test_deskew_skips_blank_image_and_canvas_over_limit(monkeypatch):
    image = Image.new("L", (100, 100), 255)
    assert deskew_image(image, max_edge=200, max_pixels=40000) is image
    monkeypatch.setattr("cargo_ai.deskew.correction_angle", lambda _image: -5)
    assert deskew_image(image, max_edge=100, max_pixels=10000) is image


def test_worker_selects_preprocessing_without_changing_embedded_extraction(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_TOKEN", "x" * 32)
    monkeypatch.delenv("AI_OCR_PREPROCESSING", raising=False)
    gold, _ = specimen(1, random.Random(10))
    data = render(gold, 0, "text")[1]
    headers = {"Content-Type": "application/pdf", "Authorization": "Bearer " + "x" * 32}
    with TestClient(app) as client:
        original = client.post("/internal/extract", headers=headers, content=data)
        monkeypatch.setenv("AI_OCR_PREPROCESSING", "deskew-v1")
        candidate = client.post("/internal/extract", headers=headers, content=data)
    assert original.status_code == candidate.status_code == 200
    baseline, deskew = original.json(), candidate.json()
    assert baseline.pop("model") == "label-parser-v1"
    assert deskew.pop("model") == "label-parser-v1-deskew-v1"
    assert baseline == deskew
