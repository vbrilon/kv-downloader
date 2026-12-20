# Design: Phase 3 fix 3, file safety (2026-12-20)

Routed from `docs/plans/2026-12-19-REVIEW_PLAN.md` § Phase 3 and
`docs/investigations/2026-12-19-codebase-review-findings.md` § "Proposed fix
order" item 3 (F10, F17, F21, F22, F23). The user delegated the design calls
for this fix (2026-12-20, "you have my permission to make decisions"), so
every call below is the executor's, made on the findings' own proposals.
Deleted when the fix merges. Plan: [`2026-12-20-file-safety.md`](2026-12-20-file-safety.md).

## Intent

Nothing the downloader does at song start, at exit or on a folder error can
delete a finished track or write it into the wrong folder; dead cleanup code
that could rename finished files goes.

## Decisions

1. **F10, `.crdownload` at song start:** set aside with
   `packages/utils/track_files.set_aside` (`X.crdownload.leftover`), never
   delete. Why: a finished track can revert to its `.crdownload` name
   (2026-12-19), and deleting it syncs the loss to Dropbox. Alternative
   (leave them in place) rejected: a live-looking `.crdownload` confuses the
   browser path's download detection and `quit()`'s wait. The method keeps
   its name (`cleanup_partial_downloads`; the DI interface uses it).
2. **F17, `quit()` wait:** wait only on `.crdownload` files directly in the
   folder last passed to `ChromeManager.set_download_path` (the current
   song), not a recursive glob of the library; no wait when none was set.
   Why: a reverted track anywhere in the library cost up to 60 s at every
   exit and twice per headless CAPTCHA swap. With decision 1, leftovers
   from earlier runs are set aside at song start, so the current folder
   holds only this run's downloads.
3. **F21, song folder can't be created:** `setup_song_folder` raises instead
   of returning the library root. Why: writing into the root overwrites
   same-named tracks of other songs; the song failing is honest (the
   per-song handler records it).
4. **F22:** delete `final_cleanup_pass`, `_needs_cleanup`,
   `_extract_track_name` and the call in `_finish_run`. Reviewers agreed
   (findings F22); the Phase 2 default was "delete if Phase 3 agrees"
   (`docs/decisions.md`, Phase 2 outcome #5).
5. **F23:** delete the `__main__` `finally` block's `*.crdownload` glob and
   removal (non-recursive on the library root, after `quit()`: matches
   nothing, and would delete a reverted track if it ever did).

**Non-goals:** F8 and the rest of the legacy path (fix 6); the rename-revert
prevention (waits on the `fs_usage` capture).
