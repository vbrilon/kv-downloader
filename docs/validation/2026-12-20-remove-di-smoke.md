# Smoke run: `packages/di/` removal, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch `feature/remove-di`
(the browser path's `DownloadManager` is now built from the concrete
classes), browser only (`SMOKE_BROWSER_ONLY=1`), key 0, scratch download
folder, *Fortunate Son* (7 tracks), `show_progress=True`.

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, 3 m 28 s; 1 track needed the Tier 1 retry |
| Renames | all 7 `📝 Cleaned filename: '<site name>' → '<track>.mp3'` correct |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |
| Missed dialogs | 1 (Distorted Electric Guitar, 5th track, mid-song); "No download file" at ~90 s, retried and succeeded |

Page state at the miss: `readyState 'complete'`, `mixer 'object'`,
`getMix 'function'`, `msSinceLoad` 120 125, `openOverlays 0`, dialog text in
the page. Same pattern as `docs/known-issues.md`, "First browser download
click can get no dialog".

Not covered: a run with `show_progress=False` (progress tracker `None`);
`test_key_folders.py::test_setup_download_context_without_progress_tracker`
covers the one call that needed a guard.
