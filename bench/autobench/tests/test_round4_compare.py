"""Round 4 tests: compare.py report loading robustness, --report-dir checks,
and re-running a model whose report already exists."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

AUTOBENCH_DIR = Path(__file__).resolve().parents[1]
if str(AUTOBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(AUTOBENCH_DIR))

import compare  # noqa: E402
import run  # noqa: E402

BOM = b"\xef\xbb\xbf"


def _sample_report(score: float, tier: str = "T1-Junior") -> dict:
    return {
        "summary": {
            "suite_autoscore": score,
            "suite_tier": tier,
            "dimension_means": {"GD": 0.9, "TS": 0.8, "ER": 0.85, "VD": 0.95, "AQ": 0.88, "AI": 0.92},
        }
    }


def _summary_json(report_dir: Path, capsys) -> dict:
    assert compare.main(["--summary-only", "--report-dir", str(report_dir), "--format", "json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_compare_reads_bom_prefixed_report(tmp_path, capsys):
    (tmp_path / "bom-model.json").write_bytes(BOM + json.dumps(_sample_report(0.7)).encode("utf-8"))
    data = _summary_json(tmp_path, capsys)
    assert data["winner"]["model"] == "bom-model"
    assert data["models"][0]["status"] == "ok"


@pytest.mark.parametrize("content", [
    "[1, 2]",
    '"just a string"',
    "42",
    "null",
    "{not json",
    '{"summary": null}',
    '{"summary": {"suite_autoscore": 0.5}}',
    '{"summary": {"suite_autoscore": "0.5", "dimension_means": {}}}',
    '{"summary": {"suite_autoscore": true, "dimension_means": {"GD": 1, "TS": 1, "ER": 1, "VD": 1, "AQ": 1, "AI": 1}}}',
    '{"summary": {"suite_autoscore": 0.5, "dimension_means": {"GD": 1}}}',
])
def test_compare_malformed_reports_become_error_rows(tmp_path, capsys, content):
    (tmp_path / "good.json").write_text(json.dumps(_sample_report(0.6)), encoding="utf-8")
    (tmp_path / "bad.json").write_text(content, encoding="utf-8")

    data = _summary_json(tmp_path, capsys)
    by_model = {m["model"]: m for m in data["models"]}
    assert by_model["bad"]["status"] == "error"
    assert by_model["good"]["status"] == "ok"
    assert data["winner"]["model"] == "good"

    assert compare.main(["--summary-only", "--report-dir", str(tmp_path)]) == 0
    assert "| @bad@ | — | error |".replace("@", chr(96)) in capsys.readouterr().out


def test_compare_report_dir_that_is_a_file_is_clean_error(tmp_path, capsys):
    target = tmp_path / "afile"
    target.write_text("x")
    assert compare.main(["--summary-only", "--report-dir", str(target)]) == 2
    err = capsys.readouterr().err
    assert "not a directory" in err
    assert "Traceback" not in err


def test_compare_rerun_replaces_existing_report(tmp_path, monkeypatch):
    """compare.py must pass --force so run.py overwrites the model's old report."""
    existing = tmp_path / "fake-model.json"
    existing.write_text(json.dumps({"summary": {}, "stale": True}), encoding="utf-8")
    calls = []

    def fake_subprocess_run(cmd, check=False):
        calls.append(cmd)
        # Exercise the real run.py CLI (noop agent, no network) with the same flags.
        report = cmd[cmd.index("--report") + 1]
        extra = ["--force"] if "--force" in cmd else []
        rc = run.main(["--task", "code-synth/001-cidr-parser", "--report", report, *extra])
        assert rc == 0, rc
        return None

    monkeypatch.setattr(compare.subprocess, "run", fake_subprocess_run)
    out = compare.run_model("fake:model", tmp_path)
    assert out == existing
    assert "--force" in calls[0]
    data = json.loads(existing.read_text())
    assert "stale" not in data
    assert data["results"]
