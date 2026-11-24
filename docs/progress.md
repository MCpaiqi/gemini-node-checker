# SDD ledger — plan: docs/superpowers/plans/2026-11-24-gemini-checker.md

- Pre-flight: parser Node records feed core/scanner; scanner Result records feed GUI/report. Keep both interfaces in models.py.
- Ruling: This is not a Git workspace. Use the new isolated gemini-node-checker directory; worktree/commit automation is inapplicable. Do not initialize or reorganize the user's existing workspace.
- Ruling: Native Tkinter layout uses a clear form, progress and results table. The design search's marketing Hero pattern is inappropriate for a desktop diagnostic utility; preserve readable status colors and keyboard-accessible labeled controls.
- Plan/spec requests are already concrete in the user's conversation; execute inline without another permission round.
- Task 1 complete: 21 parsing/classification tests went red, then passed. Real public HTML snapshots also reproduce TWN / CHN; legacy boolean markers are ignored.
- Task 2 complete: real Mihomo plus controlled HTTP CONNECT upstreams verify distinct listeners, duplicate names, owned-process termination, temporary directory removal and released ports. The test upstream initially lacked CONNECT support; corrected the fixture, without weakening production routing.
- Task 3 implementation complete: native GUI, CLI, CSV/JSON export, docs and PyInstaller entry point. GUI tested with three real nodes; filters and CSV export work. No private subscription/configuration is included in the distribution.
- Review: independent read-only reviewer found a slow-stream deadline/cancellation issue. Reproduced both failures with local trickle servers; replaced blocking Requests reads with cancellable HTTPX async I/O bounded by a total deadline. All 27 tests pass, including two slow-stream regressions. Independent re-review passed.
- Live check after network fix: TW-Balancer-01 -> CHN / 125.227.86.46; TW-Balancer-03 -> TWN / 211.75.210.58; TW-Fixed-01 -> TWN / 211.22.161.166. This is region screening only, not signed-in conversation verification.
- Distribution complete: final PyInstaller executable also tested through the GUI against three real nodes (CHN / TWN / TWN); 27 tests pass. ZIP integrity checked with an explicit file allowlist (21 entries), excluding private configuration and subscription URLs. Test GUI and private QA input cleaned up.
