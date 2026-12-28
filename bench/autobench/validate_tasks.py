#!/usr/bin/env python3
"""Schema validator for AutoBench task.yaml definitions."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any
import sys

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from version import __version__  # noqa: E402

REQUIRED_STRING_FIELDS: tuple[str, ...] = ("id", "category", "title", "description")
BUDGET_NUMERIC_FIELDS: tuple[str, ...] = ("max_wall_time_s", "max_tokens", "max_steps")
DEFAULT_TASKS_DIR = Path(__file__).parent / "tasks"


@dataclass(slots=True)
class ValidationIssue:
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message}


@dataclass(slots=True)
class ValidationResult:
    valid: bool
    checked_files: int
    task_ids: list[str] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "checked_files": self.checked_files,
            "task_ids": list(self.task_ids),
            "issues": [issue.to_dict() for issue in self.issues],
        }


def validate_task_file(path: Path) -> tuple[str | None, list[ValidationIssue]]:
    issues: list[ValidationIssue] = []
    rel = str(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [ValidationIssue(path=rel, message=f"Failed to parse YAML: {exc}")]

    if not isinstance(raw, dict):
        return None, [ValidationIssue(path=rel, message="Root YAML value must be a mapping")]

    for field_name in REQUIRED_STRING_FIELDS:
        val = raw.get(field_name)
        if not isinstance(val, str) or not val.strip():
            issues.append(
                ValidationIssue(
                    path=rel,
                    message=f"Missing or empty required string field: '{field_name}'",
                )
            )

    if "budget" in raw and raw["budget"] is not None:
        budget = raw["budget"]
        if not isinstance(budget, dict):
            issues.append(ValidationIssue(path=rel, message="Field 'budget' must be a mapping"))
        else:
            for key in BUDGET_NUMERIC_FIELDS:
                if key in budget:
                    val = budget[key]
                    if isinstance(val, bool) or not isinstance(val, (int, float)) or val <= 0:
                        issues.append(
                            ValidationIssue(
                                path=rel,
                                message=f"Field 'budget.{key}' must be a positive number",
                            )
                        )

    task_id = raw.get("id")
    normalized_id = task_id.strip() if isinstance(task_id, str) and task_id.strip() else None
    return normalized_id, issues


def validate_tasks_dir(tasks_dir: Path = DEFAULT_TASKS_DIR) -> ValidationResult:
    if not tasks_dir.exists() or not tasks_dir.is_dir():
        return ValidationResult(
            valid=False,
            checked_files=0,
            issues=[ValidationIssue(path=str(tasks_dir), message="Tasks directory does not exist")],
        )

    files = sorted(tasks_dir.rglob("task.yaml"))
    if not files:
        return ValidationResult(
            valid=False,
            checked_files=0,
            issues=[ValidationIssue(path=str(tasks_dir), message="No task.yaml files found")],
        )

    seen_ids: dict[str, Path] = {}
    task_ids: list[str] = []
    all_issues: list[ValidationIssue] = []

    for task_file in files:
        task_id, file_issues = validate_task_file(task_file)
        all_issues.extend(file_issues)
        if task_id is not None:
            if task_id in seen_ids:
                all_issues.append(
                    ValidationIssue(
                        path=str(task_file),
                        message=f"Duplicate task id '{task_id}' (already defined in {seen_ids[task_id]})",
                    )
                )
            else:
                seen_ids[task_id] = task_file
                task_ids.append(task_id)

    return ValidationResult(
        valid=len(all_issues) == 0,
        checked_files=len(files),
        task_ids=task_ids,
        issues=all_issues,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate AutoBench task.yaml files")
    parser.add_argument("--version", action="version", version=f"autobench {__version__}")
    parser.add_argument(
        "--tasks-dir",
        default=str(DEFAULT_TASKS_DIR),
        help="Root directory containing task.yaml definitions",
    )
    parser.add_argument("--json", action="store_true", help="Emit validation result as JSON")
    args = parser.parse_args(argv)

    result = validate_tasks_dir(Path(args.tasks_dir))
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        if result.valid:
            print(f"OK: validated {result.checked_files} task(s): {', '.join(result.task_ids)}")
        else:
            print(f"FAIL: {len(result.issues)} issue(s) across {result.checked_files} task file(s):")
            for issue in result.issues:
                print(f"  - {issue.path}: {issue.message}")
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
