# Smoke run: MP3 transfer deadline, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/mp3-transfer-deadline` at `0c9a319`, default mode (direct-API), key 0,
scratch download folder, *Fortunate Son* (7 tracks). The change: each MP3
fetch try has a 90 s total deadline (`docs/decisions.md`, "MP3 transfer
deadline"). A live run can't make the CDN slow, so this checks only that
normal transfers are unaffected.

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, `✅ All tracks downloaded successfully!`, song in 104.3 s |
| Route | 4 `✅ direct-API:` lines (transfers 1.8–2.1 s), then one basket.php 503 (15.7 s) sent the last 3 tracks to the browser, normal for a one-song run |
| Deadline | no `deadline` line in the log |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7; `dupes`: PASS |
