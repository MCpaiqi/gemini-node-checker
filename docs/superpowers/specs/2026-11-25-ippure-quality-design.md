# IPPure node IP quality

Add IP type and purity information to the existing isolated node scan using
`https://my.ippure.com/v1/info`. This endpoint describes its caller, so every
request must use the same node-specific authenticated proxy as the Gemini probe.

Keep Gemini, ipify and IPPure results independent. A Gemini failure still permits
IP checks; an IPPure failure must not change Gemini classification. Respect the
existing cancellation, response-size bounds and no-direct-fallback guarantees.

Display residential/datacenter and native/broadcast classifications using strict
boolean fields. Show the original `fraudScore` (0–100, lower is cleaner), without
inventing a purity percentage or unsupported risk bands. Missing, invalid and
IPv6 scores stay unknown. Record the IPPure IP separately from ipify, since
destination-based routing can produce different exits. Include country, ASN and
organization in row details and reports.

Approaches: replacing ipify would remove an existing independent measurement;
looking up ipify's IP directly is unsupported by this caller-only endpoint.
Use a separate IPPure probe, enabled by default, with a GUI checkbox and CLI
`--skip-ip-quality` switch for users who only need the original region scan.

Extend the existing PyQt6 table, search, copy, CLI output and CSV/JSON exports.
Preserve existing export fields and append quality fields. Do not add dependencies,
save subscriptions or alter system proxy settings. Rebuild the existing executable.
These are routine implementation choices within the requested addition; proceed
in the current workspace without another approval round or an automatic commit.

Sources: https://ippure.com/MyIP-Info-API.html and https://ippure.com/faq.html,
consulted 2026-11-25. The API is experimental and IPv6 has no IPPure risk score.
