# Gemini Node Checker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** A usable local subscription-to-Gemini-region checker with isolated per-node connections.

**Architecture:** Subscription parser produces immutable node identities and copied Mihomo node definitions. An owned temporary Mihomo process provides a loopback listener per node. A cancellable scanner streams conservative classifications to native GUI and CLI; reports never contain subscription links or proxy credentials.

**Tech Stack:** Python 3.10+, HTTPX async I/O, PyYAML, tkinter/ttk, pytest, installed Mihomo, PyInstaller.

**Spec:** ../specs/2026-11-24-gemini-checker-design.md

## Global Constraints

- No changes to the user's current proxy configuration or selection.
- Loopback only, private temporary config, owned-process cleanup.
- CHN / non-CHN candidate / unknown / verification page / transport failure remain distinct.
- Non-CHN does not imply logged-in generation works.
- Subscription URLs and node credentials excluded from logs and reports.

## Review Focus

- Missing or conflicting region tuples must not become a successful result.
- Malformed YAML, oversized replies, metadata nodes and duplicate names must be handled.
- Failed downloads must not leak URL tokens.
- Cancellation must stop the owned core and remove temporary node credentials.
- A real Mihomo integration must demonstrate that different nodes use distinct outbound listeners.

## Task 1 Parsing and classification

- [x] Write failing tests for full/provider YAML, duplicate identities, info entries, malformed inputs, whitespace tuples, conflicts, missing markers and challenge pages.
- [x] Run tests red, implement `subscription.py`, `models.py`, `detection.py`; run green.

## Task 2 Isolated execution and scanning

- [x] Write real-core integration tests using controlled loopback HTTP upstreams for TWN/CHN, cleanup and cancellation.
- [x] Implement `core.py` and `scanner.py` with owned process lifecycle and bounded downloads.
- [x] Run integration tests and complete suite.

## Task 3 GUI CLI and distribution

- [x] Add export tests for secret exclusion and CSV formula neutralization, then implement `report.py`.
- [x] Implement native GUI, CLI and launchers; document supported input and detection limits.
- [x] Run a small real-subscription test without publishing its URL or credentials, inspect GUI, build Windows executable.
- [x] Final independent code review; fix actionable issues with regression tests; rerun required checks.
