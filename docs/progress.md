# SDD ledger — plan: docs/superpowers/plans/2026-11-24-gemini-checker.md

## Compact results UI — 2026-11-26

- Followed the user's reference image: six result columns, independent IP type
  and native/broadcast pills, numeric risk badges with proportional bars,
  compact sidebar and combined CSV/JSON export menu.
- Replaced the concatenated bottom detail strip with an on-demand grouped
  dialog (double-click, Enter or context menu). Preserve both observed exits,
  source, timings, HTTP evidence, ASN and organization. Ctrl+C remains scoped to
  table focus; preset countries can be combined and removed independently.
- Four new Qt behavior tests went red before implementation, then passed.
  Native preview checks covered both themes, the 1020px minimum width, valid
  zero, unknown/API failure and details; previews use illustrative data only.
- Independent review found no actionable bugs and checked keyboard/dialog
  behavior. Final suite: 71 passed in 47.08s. Diff whitespace check clean.
- Built `release/GeminiNodeChecker-UI.exe`, confirmed the details and risk
  delegate are bundled, and passed a hidden packaged startup check. Existing
  release artifact preserved. Source changes are left for the user's review.

## IPPure addition — 2026-11-25

- IPv4 correction: the user's screenshot and a live API request reproduced
  IPv6 responses without `fraudScore`, `isResidential` or `isBroadcast`. The
  website comparison queried a separate IPv4. `ipv6:false` in the local Mihomo
  core cannot prevent an upstream proxy resolving a CONNECT hostname to IPv6.
- The six focused regression cases failed before the fix, then passed. Resolve
  IPPure A records through the same node, then use a numeric IPv4 CONNECT with
  the original HTTP Host and TLS hostname/certificate verification. DoH and API
  share the existing 8-second budget; failed resolution never falls back to a
  domain CONNECT or direct connection. System IPv6 settings remain untouched.
- A live before/after using the same supplied HTTP proxy changed from IPv6 with
  missing score/type fields to IPv4 with complete data. Four real local TLS
  tests verify CONNECT/SNI/Host, successful trusted TLS, wrong-host rejection and
  untrusted-certificate rejection. Independent review found no actionable issues.
- Built and startup-checked `release/GeminiNodeChecker-IPV4.exe` separately because
  the user's original executable is running; preserve its current scan results.
- IPv4 fix final verification: 67 tests passed in 45.35s, `git diff --check`
  clean, live API comparison passed, and packaged startup passed.
- Plan: `docs/superpowers/plans/2026-11-25-ippure-quality.md`.
- Baseline: 27 tests passed before edits. Parser/scanner/report tests were observed
  failing for the missing parser and endpoint interface, then all 31 new tests passed.
- Added an independent, default-enabled IPPure query through each node's proxy;
  preserve both observed exit IPs, strict type flags, valid zero score and unknown
  scores for missing/invalid data or IPv6. Gemini errors still permit IP queries.
- Ruling: the original page deadline test timed the entire node operation. Since
  the node now makes independent IP requests after a Gemini failure, measure the
  page request at `network.fetch` directly, retaining the original 0.25-second
  deadline, continuous-stream fixture and <1.2-second assertion. All scanner and
  Mihomo fixtures use local endpoints; no test needs the public IPPure service.
- Native PyQt smoke check passed: numeric sorting 0/9/75/unknown, residential
  search, row copy, mismatched exits, and light/dark rendering. Screenshots in
  ignored `build/ippure-light.png` and `build/ippure-dark.png` were inspected.
- Independent read-only review found no actionable bugs. PyInstaller build
  succeeded; packaged GUI and its child process started in a hidden smoke check.
- Final verification: 58 tests passed in 79.39s, including both real Mihomo
  integration tests; no skips. Build/test logs are in ignored `build/ippure-*.log`.

## Original implementation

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
