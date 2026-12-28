from __future__ import annotations

import json
from pathlib import Path
import sys

AUTOBENCH_DIR = Path(__file__).resolve().parents[1]
if str(AUTOBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(AUTOBENCH_DIR))

import compare  # noqa: E402
import validate_tasks  # noqa: E402


def test_real_tasks_directory_is_valid() -> None:
    result = validate_tasks.validate_tasks_dir(AUTOBENCH_DIR / "tasks")
    assert result.valid is True
    assert result.checked_files >= 3
    assert len(result.issues) == 0


def test_validate_tasks_detects_missing_fields_and_bad_budget(tmp_path: Path) -> None:
    bad_dir = tmp_path / "cat" / "001"
    bad_dir.mkdir(parents=True)
    (bad_dir / "task.yaml").write_text(
        "id: cat/001\ncategory: cat\ntitle: ''\nbudget:\n  max_steps: -5\n",
        encoding="utf-8",
    )

    result = validate_tasks.validate_tasks_dir(tmp_path)
    assert result.valid is False
    messages = [i.message for i in result.issues]
    assert any("'title'" in m for m in messages)
    assert any("'description'" in m for m in messages)
    assert any("budget.max_steps" in m for m in messages)


def test_validate_tasks_detects_duplicate_ids_and_malformed_yaml(tmp_path: Path) -> None:
    for idx in ("a", "b"):
        d = tmp_path / f"t_{idx}"
        d.mkdir()
        (d / "task.yaml").write_text(
            "id: dup/001\ncategory: test\ntitle: Demo\ndescription: Run test\n",
            encoding="utf-8",
        )
    broken = tmp_path / "t_broken"
    broken.mkdir()
    (broken / "task.yaml").write_text("id: [unterminated", encoding="utf-8")

    result = validate_tasks.validate_tasks_dir(tmp_path)
    assert result.valid is False
    assert any("Duplicate task id 'dup/001'" in i.message for i in result.issues)
    assert any("Failed to parse YAML" in i.message for i in result.issues)


def test_validate_tasks_cli_json_exit_codes(tmp_path: Path, capsys) -> None:
    good = tmp_path / "good" / "001"
    good.mkdir(parents=True)
    (good / "task.yaml").write_text(
        "id: good/001\ncategory: cyber\ntitle: OK\ndescription: Valid task\n",
        encoding="utf-8",
    )
    rc_ok = validate_tasks.main(["--tasks-dir", str(tmp_path / "good"), "--json"])
    assert rc_ok == 0
    payload_ok = json.loads(capsys.readouterr().out)
    assert payload_ok["valid"] is True
    assert payload_ok["task_ids"] == ["good/001"]

    rc_fail = validate_tasks.main(["--tasks-dir", str(tmp_path / "nonexistent"), "--json"])
    assert rc_fail == 1
    payload_fail = json.loads(capsys.readouterr().out)
    assert payload_fail["valid"] is False


def _sample_report(score: float, tier: str) -> dict:
    return {
        "summary": {
            "suite_autoscore": score,
            "suite_tier": tier,
            "dimension_means": {"GD": 0.9, "TS": 0.8, "ER": 0.85, "VD": 0.95, "AQ": 0.88, "AI": 0.92},
        }
    }


def test_compare_markdown_and_json_cli(tmp_path: Path, capsys) -> None:
    (tmp_path / "model-a.json").write_text(json.dumps(_sample_report(0.812, "B")), encoding="utf-8")
    (tmp_path / "model-b.json").write_text(json.dumps(_sample_report(0.915, "A")), encoding="utf-8")
    (tmp_path / "model-err.json").write_text(json.dumps({"summary": {}}), encoding="utf-8")

    rc_md = compare.main(["--summary-only", "--report-dir", str(tmp_path), "--format", "markdown"])
    assert rc_md == 0
    md_out = capsys.readouterr().out
    assert "## AutoBench Comparison" in md_out
    assert "**Winner:** `model-b`" in md_out
    assert "| `model-err` | — | error |" in md_out

    rc_json = compare.main(["--summary-only", "--report-dir", str(tmp_path), "--format", "json"])
    assert rc_json == 0
    data = json.loads(capsys.readouterr().out)
    assert data["winner"]["model"] == "model-b"
    assert data["winner"]["suite_autoscore"] == 0.915
    by_model = {m["model"]: m for m in data["models"]}
    assert by_model["model-a"]["status"] == "ok"
    assert by_model["model-err"]["status"] == "error"


def test_compare_empty_dir_json(tmp_path: Path, capsys) -> None:
    rc = compare.main(["--summary-only", "--report-dir", str(tmp_path), "--format", "json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data == {"models": [], "winner": None}
