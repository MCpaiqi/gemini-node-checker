# Gemini node checker design

Build a Windows desktop tool, with a Python CLI, that accepts one or more Clash/Mihomo YAML subscription URLs. Download in the local process, never through a subscription conversion service. Support a `proxies` list from a full configuration or provider YAML; provider-only wrapper configurations and URI/base64 subscriptions get a clear unsupported-format message.

Run a separate installed Mihomo binary with private temporary configuration and loopback-only HTTP listeners pinned to individual nodes. Never modify existing Clash/OpenClash settings, system proxy, router, or selected nodes. Delete temporary credentials and terminate only the child process owned by this run, including on cancellation.

For each node, query IPv4 via ipify and download the Gemini app page. Extract the observed internal three-letter region tuple, treating conflicting/missing tuples, consent/login/captcha redirects and transport errors explicitly. A non-CHN marker is a candidate, never verified conversational availability. Do not use the obsolete boolean feature flag. Export CSV/JSON without subscription URLs or node credentials.

Tkinter GUI: multiple URLs, optional subscription-download proxy, Mihomo picker/autodiscovery, optional node-name regex, bounded concurrency, progress, cancel, result filters, CSV/JSON export. Use native readable fonts, text status labels in addition to colors, and a resizable results table. Include Python source, tests, a Windows executable if the installed packager works, and a README describing limitations. Mihomo remains a separate dependency.

Approach: native Tkinter + Python, rather than a hosted website (private subscription data and local proxy processes) or CLI only (the user requested filling subscription links). Requirements and prior detection workflow already determine the approach; no extra approval round is needed for routine implementation choices.
