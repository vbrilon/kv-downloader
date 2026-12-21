# Smoke run: Phase 5 folder poll (0.5 s), 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/faster-folder-poll` at `7aa330f`, browser only
(`SMOKE_BROWSER_ONLY=1`), key 0, scratch download folder, *Fortunate Son*
(7 tracks). Timing comparison: `docs/baselines/2026-12-20-browser-path-phase5.md`.

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, 185.7 s; 1 track needed the Tier 1 retry |
| Renames | all 7 `📝 Cleaned filename` correct |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |
| Ready → file found | median 1.6 s (before: 2.1 s); every file "written 0 s ago" |
| Missed dialogs | 1 (Drum Kit, 2nd track); "No download file" at ~90 s, retried and succeeded |

Page state at the miss: `readyState 'complete'`, `openOverlays 0`,
`msSinceLoad` 53 921. Same pattern as `docs/known-issues.md`, "First
browser download click can get no dialog".

The run used `7aa330f`; the follow-up commit (quit-wait logs the
live-download count only when it changes) is unit-tested, not smoke-run.
