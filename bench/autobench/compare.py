#!/usr/bin/env python3
"""
AutoBench multi-model comparison.
Runs the benchmark against multiple Ollama models and produces a side-by-side table or JSON report.

Usage:
  python compare.py qwen2.5-coder:3b qwen2.5-coder:7b-instruct hancock-auditor:latest
  python compare.py --summary-only --report-dir results/ --format markdown
  python compare.py --summary-only --report-dir results/ --format json

Outputs:
  - JSON per model in results/<model>.json
  - Markdown table or JSON report to stdout
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from version import __version__  # noqa: E402

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"


def run_model(model: str, results_dir: Path) -> Path:
    safe = model.replace(":", "-").replace("/", "_")
    out = results_dir / f"{safe}.json"
    print(f"\n=== Running {model} → {out.name} ===", flush=True)
    subprocess.run([
        sys.executable, "-u", str(ROOT / "run.py"),
        "--all", "--agent", "ollama", "--model", model,
        "--report", str(out),
        # run.py refuses to overwrite an existing report unless --force is
        # given; re-benchmarking a model is meant to replace its old report.
        "--force",
    ], check=False)
    return out


DIMENSIONS = ("GD", "TS", "ER", "VD", "AQ", "AI")


def load(path: Path) -> dict | None:
    """Load a report file.

    Returns None if the file does not exist. A file that cannot be read or
    parsed, or whose top-level JSON value is not an object, is returned as an
    error report (no usable summary) so it shows up as an error row instead
    of crashing or silently disappearing. A leading UTF-8 BOM is tolerated.
    """
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {"summary": {}, "load_error": "unreadable or invalid JSON"}
    if not isinstance(data, dict):
        return {"summary": {}, "load_error": "report is not a JSON object"}
    return data


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def scored_summary(report: Any) -> dict | None:
    """Return the summary if the report can be rendered as a scored row, else None."""
    if not isinstance(report, dict):
        return None
    summary = report.get("summary")
    if not isinstance(summary, dict) or not _is_number(summary.get("suite_autoscore")):
        return None
    means = summary.get("dimension_means")
    if not isinstance(means, dict) or not all(_is_number(means.get(d)) for d in DIMENSIONS):
        return None
    return summary


def format_table(reports: dict[str, dict]) -> str:
    rows = []
    rows.append("| Model | AutoScore | Tier | GD | TS | ER | VD | AQ | AI |")
    rows.append("|-------|-----------|------|----|----|----|----|----|-----|")
    for model, report in reports.items():
        s = scored_summary(report)
        if s is None:
            rows.append(f"| `{model}` | — | error | — | — | — | — | — | — |")
            continue
        m = s["dimension_means"]
        rows.append(
            f"| `{model}` | **{s['suite_autoscore']:.3f}** | {s['suite_tier']} | "
            f"{m['GD']:.2f} | {m['TS']:.2f} | {m['ER']:.2f} | "
            f"{m['VD']:.2f} | {m['AQ']:.2f} | {m['AI']:.2f} |"
        )
    return "\n".join(rows)


def build_json_report(reports: dict[str, dict]) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    scored: list[tuple[str, dict[str, Any]]] = []
    for model, report in reports.items():
        summary = scored_summary(report)
        if summary is None:
            entries.append({
                "model": model,
                "status": "error",
                "suite_autoscore": None,
                "suite_tier": "error",
                "dimension_means": {},
            })
            continue
        entry = {
            "model": model,
            "status": "ok",
            "suite_autoscore": float(summary["suite_autoscore"]),
            "suite_tier": summary.get("suite_tier"),
            "dimension_means": dict(summary.get("dimension_means", {})),
        }
        entries.append(entry)
        scored.append((model, entry))

    winner = None
    if scored:
        best_model, best_entry = max(scored, key=lambda kv: kv[1]["suite_autoscore"])
        winner = {
            "model": best_model,
            "suite_autoscore": best_entry["suite_autoscore"],
            "suite_tier": best_entry["suite_tier"],
        }
    return {"models": entries, "winner": winner}


def format_report(reports: dict[str, dict], fmt: str = "markdown") -> str:
    if fmt == "json":
        return json.dumps(build_json_report(reports), indent=2)
    if fmt != "markdown":
        raise ValueError(f"Unsupported report format: {fmt}")

    lines = ["", "## AutoBench Comparison", "", format_table(reports), ""]
    scored = [
        (name, rep)
        for name, rep in reports.items()
        if scored_summary(rep) is not None
    ]
    if scored:
        best = max(scored, key=lambda kv: kv[1]["summary"]["suite_autoscore"])
        lines.append(
            f"**Winner:** `{best[0]}` "
            f"(AutoScore = {best[1]['summary']['suite_autoscore']:.3f}, "
            f"{best[1]['summary']['suite_tier']})"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="AutoBench multi-model comparison")
    p.add_argument("--version", action="version", version=f"autobench {__version__}")
    p.add_argument("models", nargs="*", help="Ollama models to benchmark")
    p.add_argument("--report-dir", default=str(RESULTS), help="Where to write JSON reports")
    p.add_argument("--summary-only", action="store_true",
                   help="Skip running; just summarize existing reports in --report-dir")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown",
                   help="Output report format (markdown or json)")
    args = p.parse_args(argv)

    results_dir = Path(args.report_dir)
    if results_dir.exists() and not results_dir.is_dir():
        print(f"ERR: --report-dir is not a directory: {results_dir}", file=sys.stderr)
        return 2
    try:
        results_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"ERR: cannot use --report-dir {results_dir}: {exc}", file=sys.stderr)
        return 2

    reports: dict[str, dict] = {}

    if args.summary_only:
        for f in sorted(results_dir.glob("*.json")):
            data = load(f)
            if data is not None:
                reports[f.stem] = data
    else:
        if not args.models:
            print("ERR: pass at least one model name, or use --summary-only", file=sys.stderr)
            sys.exit(1)
        for m in args.models:
            out = run_model(m, results_dir)
            data = load(out)
            if data:
                reports[m] = data

    if not reports:
        if args.format == "json":
            print(json.dumps({"models": [], "winner": None}, indent=2))
        else:
            print("No reports to summarize.")
        return 0

    print(format_report(reports, fmt=args.format))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
