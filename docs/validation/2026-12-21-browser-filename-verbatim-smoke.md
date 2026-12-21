# Smoke run: browser path keeps the sanitized track name, 2026-12-21

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/legacy-filename-match` at `f8e09ff`: `clean_downloaded_filename`
names the file `<sanitized track name>.mp3` verbatim instead of turning `_`
into spaces. Browser-only (`SMOKE_BROWSER_ONLY=1`), key 0, scratch download
folder, *Fortunate Son* (7 tracks). The run started at 00:09:54.

| Check | Result |
|---|---|
| Tracks | 7/7 by the browser, 0 direct-API, exit 0, 126 s (18 s/track) |
| First-click misses | 0 of 7 clicks, no Tier 1 retry |
| Renames | all 7 `📝 Cleaned filename: '<site name>' → '<track>.mp3'` correct |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |

No track of this song has `_` or `<>:"/\|?*` in its name, so the run checks
only that ordinary renames are unchanged; the `_` case is covered by
`tests/unit/test_filename_cleanup.py::test_sanitized_track_name_is_kept_verbatim`.

The site remembered *Fortunate Son* at key +2 before the run; setup clicked
it back to 0 (`🎛️ mixer state … key=0` on every track), so the site now
remembers it at 0.

A first attempt the same night exited before login: the one-song YAML lacked
the top-level `songs:` key (`'list' object has no attribute 'get'`).
