# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.1.0] - 2026-12-28

### Added
- `--version` flag on `bench/autobench/run.py`, `compare.py`, `validate_tasks.py` and `eval/evaluate.py`, reporting `1.1.0` to match release v1.1.0 (shared `bench/autobench/version.py`).
- `run.py --force` and `eval/evaluate.py --force` to allow overwriting an existing report/output file.
- Tests for the `run.py` CLI and the previously untested `eval/evaluate.py` (`bench/autobench/tests/test_round3_cli.py`).

### Changed
- `run.py` validates input before running: malformed `--task` values (must be `category/name`), unknown `--agent` names, and bad `--report` paths now produce a clear error and a non-zero exit instead of a traceback; an unknown `--category` lists the known categories and exits 1.
- `eval/evaluate.py` rejects unknown or empty `--benchmarks` names with a clear error (exit 2) instead of silently ignoring them and writing a 0% result. Names are case-insensitive and whitespace-tolerant.

### Behavior changes
- `run.py --report PATH` and `eval/evaluate.py --output PATH` no longer overwrite an existing file unless `--force` is passed.

## [1.0.0]
- Initial standalone release.
