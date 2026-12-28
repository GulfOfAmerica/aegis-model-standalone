"""Round 3 tests: --version flags, run.py input validation, report overwrite
protection, and the previously untested eval/evaluate.py CLI."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

AUTOBENCH_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = AUTOBENCH_DIR.parents[1]
if str(AUTOBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(AUTOBENCH_DIR))

import compare  # noqa: E402
import run  # noqa: E402
import validate_tasks  # noqa: E402
from version import __version__  # noqa: E402


def _load_evaluate():
    spec = importlib.util.spec_from_file_location("aegis_evaluate", REPO_ROOT / "eval" / "evaluate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


evaluate = _load_evaluate()


# ---------------------------------------------------------------- versions
def test_version_matches_release():
    assert __version__ == "1.1.0"
    assert evaluate.__version__ == __version__


@pytest.mark.parametrize("module", [run, compare, validate_tasks])
def test_autobench_version_flag(module, capsys):
    with pytest.raises(SystemExit) as exc:
        module.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"autobench {__version__}"


def test_evaluate_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        evaluate.main(["--version"])
    assert exc.value.code == 0
    assert f"aegis-eval {__version__}" in capsys.readouterr().out


# ---------------------------------------------------------------- run.py
def test_run_list_returns_zero(capsys):
    assert run.main(["--list"]) == 0
    assert "code-synth/001-cidr-parser" in capsys.readouterr().out


def test_run_no_selection_prints_help(capsys):
    assert run.main([]) == 0
    assert "usage:" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["cidr-parser", "/001-cidr-parser", "code-synth/"])
def test_run_task_requires_category_slash_name(bad, capsys):
    assert run.main(["--task", bad]) == 2
    assert "category/name" in capsys.readouterr().err


def test_run_unknown_task_returns_one(capsys):
    assert run.main(["--task", "code-synth/does-not-exist"]) == 1
    assert "task not found" in capsys.readouterr().out


def test_run_unknown_category_lists_known(capsys):
    assert run.main(["--category", "nope"]) == 1
    out = capsys.readouterr().out
    assert "Known categories" in out and "code-synth" in out


def test_run_unknown_agent_is_clear_error(capsys):
    assert run.main(["--all", "--agent", "gpt"]) == 2
    err = capsys.readouterr().err
    assert "unknown agent" in err and "noop" in err


def test_run_single_task_writes_report(tmp_path):
    report = tmp_path / "r.json"
    assert run.main(["--task", "code-synth/001-cidr-parser", "--report", str(report)]) == 0
    data = json.loads(report.read_text())
    assert data["results"][0]["task"] == "code-synth/001-cidr-parser"


def test_run_report_overwrite_protection(tmp_path, capsys):
    report = tmp_path / "r.json"
    report.write_text("keep me")
    args = ["--task", "code-synth/001-cidr-parser", "--report", str(report)]
    assert run.main(args) == 2
    assert report.read_text() == "keep me"
    assert "--force" in capsys.readouterr().err
    assert run.main(args + ["--force"]) == 0
    assert json.loads(report.read_text())["results"]


def test_run_report_bad_paths(tmp_path, capsys):
    assert run.main(["--all", "--report", str(tmp_path)]) == 2
    assert "directory" in capsys.readouterr().err
    assert run.main(["--all", "--report", str(tmp_path / "missing" / "r.json")]) == 2
    assert "does not exist" in capsys.readouterr().err


# ---------------------------------------------------------------- evaluate.py
def test_parse_benchmarks_all_and_selection():
    assert evaluate.parse_benchmarks("all") == ["cwe", "mitre", "code-review"]
    assert evaluate.parse_benchmarks(" CWE , code-review ") == ["cwe", "code-review"]
    assert evaluate.parse_benchmarks("mitre,cwe,mitre") == ["cwe", "mitre"]
    assert evaluate.parse_benchmarks("mitre,all") == ["cwe", "mitre", "code-review"]


@pytest.mark.parametrize("bad", ["", " , ", "cwe,bogus"])
def test_parse_benchmarks_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        evaluate.parse_benchmarks(bad)


def test_evaluate_unknown_benchmark_exits_two(tmp_path, capsys):
    out = tmp_path / "e.json"
    with pytest.raises(SystemExit) as exc:
        evaluate.main(["--benchmarks", "bogus", "--output", str(out)])
    assert exc.value.code == 2
    assert "unknown benchmark" in capsys.readouterr().err
    assert not out.exists()


def test_evaluate_writes_selected_benchmarks(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "query_model", lambda *a, **k: "buffer overflow")
    out = tmp_path / "e.json"
    assert evaluate.main(["--benchmarks", "cwe", "--output", str(out)]) == 0
    data = json.loads(out.read_text())
    assert list(data["benchmarks"]) == ["cwe_top25"]
    assert data["benchmarks"]["cwe_top25"]["score"] == 20.0


def test_evaluate_overwrite_protection(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(evaluate, "query_model", lambda *a, **k: "nothing")
    out = tmp_path / "e.json"
    out.write_text("keep me")
    with pytest.raises(SystemExit) as exc:
        evaluate.main(["--benchmarks", "cwe", "--output", str(out)])
    assert exc.value.code == 2
    assert out.read_text() == "keep me"
    assert evaluate.main(["--benchmarks", "cwe", "--output", str(out), "--force"]) == 0
    assert json.loads(out.read_text())["model"] == "aegis"


def test_evaluate_output_bad_paths(tmp_path):
    with pytest.raises(SystemExit):
        evaluate.main(["--output", str(tmp_path)])
    with pytest.raises(SystemExit):
        evaluate.main(["--output", str(tmp_path / "missing" / "e.json")])
