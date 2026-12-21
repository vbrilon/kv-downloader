# Smoke run: Phase 4 step 3 (deletions), 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end") and from
`docs/known-issues.md`, "First browser download click can get no dialog".
Recipe: [`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/phase4-step3-deletions`, browser only (`SMOKE_BROWSER_ONLY=1`),
key 0, scratch download folder, *Fortunate Son* (7 tracks).

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, 4 m 59 s; 2 tracks needed the Tier 1 retry |
| Renames (the rewritten `clean_downloaded_filename`) | all 7 `📝 Cleaned filename: '<site name>' → '<track>.mp3'` correct |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 |
| Missed dialogs | 2 (Drum Kit, Distorted Electric Guitar: mid-song, not the first track); each ended "No download file" at ~90 s, retried and succeeded |
| Page-state log | first live `🔎 No-dialog page state` lines; no account data (path, ready state, generic dialog text) |

Page state at both misses:
`readyState 'complete'`, `mixer 'object'`, `getMix 'function'`,
`msSinceLoad` 41 618 and 175 147, `openOverlays 0`, `modalText` "Your
download will begin in a moment…" (the dialog's content is in the page, the
overlay is not open). Read in `docs/known-issues.md`, "First browser
download click can get no dialog".
