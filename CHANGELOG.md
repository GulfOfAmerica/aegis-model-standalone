# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.2.0] - 2026-12-28

### Fixed
- `compare.py <model>` can re-benchmark a model whose report already exists in the report directory. Since v1.1.0, `run.py` refuses to overwrite an existing `--report` file, so the re-run was refused and `compare.py` summarized the stale report. `compare.py` now passes `--force` to `run.py` for the per-model report it writes itself.
- `compare.py` reads report files that start with a UTF-8 BOM instead of silently skipping them.
- `compare.py` no longer crashes with a traceback on report files that are valid JSON but not objects (lists, strings, numbers, `null`), on reports whose `summary` is `null` or not an object, or on scored-looking reports with a missing or non-numeric `suite_autoscore` or `dimension_means`. These are shown as error rows.
- `compare.py --report-dir PATH` exits 2 with a clear `ERR:` message when `PATH` is an existing file or cannot be created, instead of a traceback.

### Changed
- CI now also runs on Python 3.13 and caches pip downloads.
- AutoBench README now matches the code: the single-task example uses an existing task (`code-synth/001-cidr-parser`), the scoring-tier table uses the tier names and thresholds emitted by `scorer.py`, and the architecture tree lists the files and tasks that actually exist.

### Added
- Tests for the `compare.py` fixes (`bench/autobench/tests/test_round4_compare.py`).

### Behavior changes
- `compare.py --summary-only` lists report files that are unreadable or not valid JSON as error rows. Previously they were skipped silently, so a directory containing only such files now shows an error row instead of "No reports to summarize."
- Re-running `compare.py` for a model replaces that model's existing JSON report in the report directory (the behavior before v1.1.0).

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
