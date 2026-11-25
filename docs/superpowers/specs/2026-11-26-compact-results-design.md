# Compact node results

The user's supplied screenshot is the visual specification: a compact two-column
desktop utility with subscription/settings cards on the left, four KPI cards,
progress and a six-column table on the right. Use the established PyQt6 stack and
blue/white palette (#2563EB, #FFFFFF, #F3F6FB), with green (#10B981), amber
(#D97706) and rose (#E11D48) data accents. Retain the Windows Chinese UI font and
monospaced IP addresses; support both existing themes.

The table shows node name, Gemini region, exit IPv4, IP type, native/broadcast
attribute and numeric risk score with a proportional bar. Show short semantic
badges instead of a separate verbose detection-status column. Unknown scores
remain explicitly unknown, never a zero-length clean score. Risk colors are a
visual aid to the original score, not a new categorical assessment.

Remove the concatenated bottom detail strip. Open a grouped details dialog from
double-click, Enter or the context menu; preserve Ctrl+C row copy. Put source,
HTTP, timing, both observed IPs, geography, ASN/organization and explanations in
that dialog. Prefer IPPure in the main IP column; when only ipify is available,
identify that source explicitly in the cell tooltip and details. Export all
existing fields unchanged.

Compact the sidebar, collapse subscription-download proxy options, allow multiple
country presets, combine export buttons into a menu and retain import/drag/drop,
cancel and filtering. Do not change scanner/network behavior. The screenshot
already selects the design approach; routine details can be resolved inline.

Verify selection/copy after sorting, separate type attributes, zero/unknown risk,
same-name nodes, preset toggling and details with conflicting exits. Inspect
light/dark screenshots at default and minimum sizes, run the full suite and build
a separate local UI executable so the published v0.1.1 artifact stays intact.
