# Smoke run: Phase 4 step 2 (browser time limits), 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end") and from
`docs/known-issues.md`, "Legacy Selenium fallback timeouts unbounded".
Recipe: [`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/phase4-step2-browser-timeouts`, browser only
(`SMOKE_BROWSER_ONLY=1`), key 0, scratch download folder, *Fortunate Son*
(7 tracks).

| Check | Result |
|---|---|
| Tracks | 7/7 on the first try, exit 0, 1 m 46 s (step 1's run A: 3 m 20 s, one first-click miss) |
| Click to file | 8–25 s per track (`✅ File for …, N s after the click` lines), inside the 7.7–37.6 s seen before |
| Partials | every track logged `Download in progress` before its file, so the growth tracking saw Chrome's partials |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000 |
| Failures | none: no "No download file", "Download incomplete", stop-after-3, or "Monitoring" line |

Not exercised: the first-click miss did not happen, so the
`🔎 No-dialog page state` line was not seen live yet; nor were the late-file
wait, a stall, or the stop-after-3 (unit-tested only).
