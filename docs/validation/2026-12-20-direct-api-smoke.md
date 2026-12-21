# Smoke run: direct-API after a CAPTCHA solve, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). The standing follow-up "when
a CAPTCHA is solved, run a direct-API smoke at once" (`HANDOFF.md`). `main`
at `c36b5cc` (after PR #45), direct-API mode, key 0, scratch download
folder, *Fortunate Son* (7 tracks). The user solved the CAPTCHA at 22:45;
the run started at 22:46.

| Check | Result |
|---|---|
| Tracks | 7/7 by direct-API, 0 browser, exit 0, 57.6 s (8.2 s/track) |
| basket.php 503s | 0 of 7 |
| Labels | all 7 `[verified '<label>']` |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |

Per track: basket 0.7–6.7 s, render 0.3–7.1 s, transfer 1.6–2.3 s.
`capture_session: snapshotted 7 cookies`.

First live direct-API check since fix 2 (PR #34); it also calibrates the
audio check's `LOW` floor (recipe, "Audio check").
