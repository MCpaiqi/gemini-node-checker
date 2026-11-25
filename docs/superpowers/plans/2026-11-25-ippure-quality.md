# IPPure Quality Implementation Plan

> Execute inline with test-driven development and verification before completion.

**Goal:** Add per-node IP type and purity checks to GUI, CLI and reports.

**Architecture:** A typed `IPQuality` record, an isolated parser and a bounded
IPPure request through the existing node proxy. Store it on `Result.ip_quality`.

**Tech Stack:** Python 3.10+, httpx, PyQt6, pytest, PyInstaller; no new dependencies.

**Spec:** `docs/superpowers/specs/2026-11-25-ippure-quality-design.md`

## Constraints and review focus

- Preserve existing Result positional arguments and export fields.
- Invalid/missing/boolean/out-of-range scores must never look clean; zero is valid.
- IPv6 risk scores are unavailable; missing flags must not become false.
- HTTP 429, malformed/oversized JSON, timeouts and cancellation stay independent
  of Gemini classification, with bounded responses and sanitized error details.
- Distinct exits must stay visible; routing tests must use local endpoints only.

## Tasks

1. [x] Add parser tests for valid data, zero score, unknown flags, invalid JSON,
   schema changes and IPv6; observe failure. Implement `IPQuality` in models.py,
   and `parse_ip_quality(raw: str) -> IPQuality` in ip_quality.py. Run parser tests.
2. [x] Test scanner success/failure independence, cancellation and disabled probes;
   extend the real Mihomo routing test with per-upstream quality responses.
   Add `ProbeEndpoints.ip_quality` and `check_ip_quality=True` to scanner APIs.
   Run scanner and routing tests.
3. [x] Add export coverage for score zero, unknown values and formula escaping.
   Extend report.py, GUI table/details/search/copy, checkbox and CLI switch/output.
   Verify GUI with representative results in light/dark themes and numeric sorting.
4. [x] Update README, run `python -m pytest -q`, inspect the diff, rebuild with the
   documented PyInstaller command and smoke-test the packaged app. Record evidence.

Verification: 58 tests passed (including both real Mihomo integration tests),
`git diff --check` clean, native GUI behavior/rendering checked, PyInstaller exit
code 0, and packaged GUI parent/child startup checked. No automatic commit.
