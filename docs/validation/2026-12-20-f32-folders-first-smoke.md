# Smoke run: F32 folders before Chrome, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/f31-f32-minor-fixes` at `a17967b`, default mode (direct-API), key 0,
scratch download folder, *Fortunate Son* (7 tracks). The change:
`setup_folders()` now runs before `setup_driver()` (`docs/decisions.md`,
"F31 closed, F32 fixed").

| Check | Result |
|---|---|
| Missing drive (offline) | `SMOKE_DOWNLOAD_FOLDER` under a parent that doesn't exist: `FileNotFoundError` from `setup_folders`, no `Starting Chrome` line, exit 1: PASS |
| Tracks | 7/7, exit 0, `✅ All tracks downloaded successfully!`, song in 78.5 s |
| Route | 7 `✅ direct-API:` lines, 0 browser clicks, 0 basket.php 503s, no Fastly challenge |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |
