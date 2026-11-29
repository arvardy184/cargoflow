"""Generate an offline field accuracy dashboard from a completed evaluation."""

import argparse
import html
import json
from pathlib import Path


def render(source: Path, output: Path) -> None:
    report = json.loads(source.read_text())
    metrics = report["metrics"]
    rows = "".join(
        f"<tr><th>{html.escape(k)}</th><td><meter min='0' max='1' value='{float(v)}'></meter></td><td>{v:.1%}</td></tr>"
        for k, v in metrics["exactByField"].items()
    )
    output.write_text(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CargoFlow extraction benchmark</title>
<style>body{{font:17px/1.5 system-ui;color:#163345;max-width:55rem;margin:auto;padding:2rem}}
th,td{{padding:.35rem;text-align:left}}meter{{width:clamp(4rem,20vw,16rem)}}small{{color:#456}}</style>
<main><h1>Bill of lading extraction</h1><p>{html.escape(report["model"])} · {report["sampleCount"]} held-out documents · {html.escape(report["datasetVersion"])}</p>
<h2>Exact match by field</h2><table><thead><tr><th>Field</th><th colspan="2">Exact match</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Document outcomes</h2><p>{metrics["allFieldsCorrect"]:.0%} fully correct · {metrics["humanReviewRate"]:.0%} routed to review · {metrics["failureRate"]:.0%} failed</p>
<p>Mean {metrics["meanLatencySeconds"]:.3f} s · p95 {metrics["p95LatencySeconds"]:.3f} s per extraction.</p>
<small>Run completed {html.escape(report["timestampUTC"])}. Source data and error counts are in the <a href="{html.escape(source.name)}">evaluation JSON</a>.</small></main></html>
""")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    render(args.source, args.output)
