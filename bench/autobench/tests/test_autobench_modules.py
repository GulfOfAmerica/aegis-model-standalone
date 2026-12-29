"""Tests for AutoBench adapter sandboxing, comparison tables, sandbox helpers, and task specs."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

AUTOBENCH_ROOT = Path(__file__).resolve().parents[1]
if str(AUTOBENCH_ROOT) not in sys.path:
    sys.path.insert(0, str(AUTOBENCH_ROOT))

import compare
from adapters.ollama_agent import OllamaAgent
from sandbox import DockerSandbox, SandboxResult, docker_available
from scorer import (
    score_artifact_quality,
    score_error_recovery,
    score_goal_decomposition,
    score_tool_selection,
    TraceEvent,
)


class TestOllamaAgentSandboxContainment:
    def test_write_and_read_inside_workspace(self, tmp_path):
        agent = OllamaAgent(model="dummy")
        trace: list[dict] = []
        msg = agent._write("nested/out.txt", "hello world", str(tmp_path), trace)
        assert "wrote 11 bytes" in msg
        assert trace[-1]["success"] is True

        content = agent._read("nested/out.txt", str(tmp_path), trace)
        assert content == "hello world"
        assert trace[-1]["success"] is True

    def test_write_blocks_relative_traversal(self, tmp_path):
        agent = OllamaAgent(model="dummy")
        trace: list[dict] = []
        msg = agent._write("../escape.txt", "bad", str(tmp_path), trace)
        assert msg.startswith("ERR:")
        assert "escapes workspace sandbox" in msg
        assert trace[-1]["success"] is False
        assert not (tmp_path.parent / "escape.txt").exists()

    def test_read_blocks_absolute_path_escape(self, tmp_path):
        agent = OllamaAgent(model="dummy")
        trace: list[dict] = []
        msg = agent._read("/etc/hosts", str(tmp_path), trace)
        assert msg.startswith("ERR:")
        assert "escapes workspace sandbox" in msg
        assert trace[-1]["success"] is False

    def test_shell_and_verify_block_privilege_escalation(self, tmp_path):
        agent = OllamaAgent(model="dummy")
        trace: list[dict] = []
        out_shell = agent._shell("sudo id", str(tmp_path), trace)
        assert "blocked" in out_shell
        assert trace[-1]["success"] is False

        out_verify = agent._verify("sudo pytest", str(tmp_path), trace)
        assert "blocked" in out_verify
        assert trace[-1]["kind"] == "verify"
        assert trace[-1]["success"] is False


class TestCompareHelpers:
    def test_load_missing_and_corrupt_json(self, tmp_path):
        assert compare.load(tmp_path / "missing.json") is None
        bad = tmp_path / "bad.json"
        bad.write_text("{not valid json")
        # Round 4: corrupt reports load as an error report so they are shown
        # as an error row instead of being silently skipped.
        loaded = compare.load(bad)
        assert loaded == {"summary": {}, "load_error": "unreadable or invalid JSON"}
        assert compare.scored_summary(loaded) is None

        good = tmp_path / "good.json"
        good.write_text(json.dumps({"summary": {"suite_autoscore": 0.75}}))
        assert compare.load(good) == {"summary": {"suite_autoscore": 0.75}}

    def test_format_table_handles_scored_and_error_reports(self):
        reports = {
            "aegis": {
                "summary": {
                    "suite_autoscore": 0.85,
                    "suite_tier": "T4-Senior",
                    "dimension_means": {
                        "GD": 0.9, "TS": 0.8, "ER": 1.0,
                        "VD": 0.75, "AQ": 0.9, "AI": 0.85,
                    },
                }
            },
            "broken": {"summary": {"error": "no tasks scored"}},
        }
        table = compare.format_table(reports)
        assert "`aegis`" in table
        assert "**0.850**" in table
        assert "`broken` | — | error" in table

    def test_main_summary_only_with_error_reports_does_not_crash(self, tmp_path, capsys, monkeypatch):
        (tmp_path / "broken.json").write_text(json.dumps({"summary": {"error": "no tasks scored"}}))
        monkeypatch.setattr(sys, "argv", ["compare.py", "--summary-only", "--report-dir", str(tmp_path)])
        compare.main()
        out = capsys.readouterr().out
        assert "AutoBench Comparison" in out
        assert "Winner:" not in out


class TestScorerEdgeCases:
    def test_non_positive_optimal_steps_clamped(self):
        trace = [TraceEvent("plan", payload={"steps": ["a", "b"]})]
        assert score_goal_decomposition(trace, 0) == 0.5
        assert score_goal_decomposition(trace, -3) == 0.5

    def test_non_positive_optimal_tool_count_clamped(self):
        trace = [TraceEvent("tool_call", "shell")]
        assert score_tool_selection(trace, 0) == 1.0

    def test_recovery_and_artifact_clamped_to_unit_interval(self):
        assert score_error_recovery([], 2, 5) == 1.0
        assert score_artifact_quality(10, 5) == 1.0


class TestSandboxAndTaskSpecs:
    def test_cleanup_removes_artifacts_dir(self, tmp_path):
        work = tmp_path / "work"
        work.mkdir()
        (work / "a.txt").write_text("x")
        sb = DockerSandbox()
        sb.cleanup(SandboxResult(0, "", "", str(work)))
        assert not work.exists()

    def test_docker_available_handles_missing_binary(self):
        with patch("sandbox.subprocess.run", side_effect=FileNotFoundError):
            assert docker_available() is False

    def test_all_task_yaml_specs_parse(self):
        yaml = pytest.importorskip("yaml")
        task_yamls = sorted((AUTOBENCH_ROOT / "tasks").glob("**/task.yaml"))
        assert len(task_yamls) >= 3
        for path in task_yamls:
            data = yaml.safe_load(path.read_text())
            assert isinstance(data, dict), f"{path} did not parse to dict"
            assert data.get("id") or data.get("name"), f"{path} missing id/name"
