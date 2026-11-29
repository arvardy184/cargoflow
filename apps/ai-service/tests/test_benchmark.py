import json

from benchmark.evaluate import metrics
from benchmark.generate import generate


def test_misses_hallucinations_failures_and_multivalue_scoring():
    gold = {"documentNumber": "A", "containerNumbers": ["A", "B"], "estimatedDeliveryAt": None}
    predicted = {
        "documentNumber": "a",
        "containerNumbers": ["B", "C"],
        "estimatedDeliveryAt": "invented",
    }
    rows = [
        {
            "gold": gold,
            "predicted": predicted,
            "route": "REVIEW_REQUIRED",
            "media": "text",
            "latencySeconds": 1,
        },
        {"gold": gold, "predicted": None, "route": "FAILED", "media": "text", "latencySeconds": 3},
    ]
    m = metrics(rows)
    assert m["normalizedByField"]["documentNumber"] == 0.5
    assert m["exactByField"]["documentNumber"] == 0
    assert m["missingFieldHallucinationRate"] == 0.5 and m["failureRate"] == 0.5
    assert m["recall"] == 0.33333 and m["precision"] == 0.5
    assert m["meanLatencySeconds"] == 2 and m["p95LatencySeconds"] == 3


def test_generator_is_byte_reproducible_and_split_by_family(tmp_path):
    for name in ("a", "b"):
        generate(tmp_path / name, count=8)
    a = (tmp_path / "a" / "manifest.json").read_bytes()
    assert a == (tmp_path / "b" / "manifest.json").read_bytes()
    rows = json.loads(a)["records"]
    assert {r["family"] for r in rows if r["split"] == "development"}.isdisjoint(
        {r["family"] for r in rows if r["split"] == "heldout"}
    )
