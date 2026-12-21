# Smoke run: end-of-run leftover cleanup, 2026-12-21

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`worktree-leftover-cleanup` at `579158c` (the cleanup plus review fixes;
`docs/decisions.md`, "2026-12-21: delete leftovers once the song is
complete"). Default mode (direct-API), key 0, scratch download folder,
*Fortunate Son* (7 tracks). Before the run the scratch song folder held two
planted files: `Bass.mp3.part.leftover` (direct-API style) and
`Creedence_Clearwater_Revival_Fortunate_Son(Bass_Custom_Backing_Track).mp3.crdownload.leftover.1`
(browser style, an older run's numbering).

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, 104 s; all by the browser (below) |
| Cleanup | `🗑️ DELETED 2 LEFTOVER(S), song complete:` naming both planted files; no KEPT list |
| Folder ≥ 60 s after the run | 7 `.mp3`, nothing else |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |

Fastly challenged direct-API on the first `begin_download.html` poll
(`Direct-API still challenged but the browser is not — switching to browser
downloads for the rest of this run`), 15 minutes after the previous smoke
run: the recipe's expectation for runs close together. The cleanup doesn't
depend on the download path.

The keep cases (incomplete song, `--keep-leftovers`, a failed delete, a
folder that can't be listed) are covered by `tests/unit/test_leftover_cleanup.py`
only.
