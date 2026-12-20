# File safety (Phase 3 fix 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Song start, exit and a folder error can no longer delete a finished track or write it into the wrong folder; dead cleanup code that could rename finished files is removed.

**Architecture:** `FileManager.cleanup_partial_downloads` sets `.crdownload` files aside with the existing `packages/utils/track_files.set_aside`; `ChromeManager` remembers the download path it last set and `quit()` waits only there; `setup_song_folder` raises; three dead methods and two dead cleanup blocks are deleted.

**Tech Stack:** Python 3.14, pytest with `unittest.mock`.

**Spec:** [`2026-12-20-file-safety-design.md`](2026-12-20-file-safety-design.md) (decisions 1–5, with reasons). Findings: `docs/investigations/2026-12-19-codebase-review-findings.md` F10, F17, F21, F22, F23.

## Global Constraints

- Worktree `.claude/worktrees/fix2-direct-api-safety` (reused), branch `feature/fix3-file-safety` from `origin/main` @ `5f6a2a4`.
- `PY=/Users/victorbrilon/Code/kv-downloader/bin/python`; tests from the worktree root under `(ulimit -u $(( $(ps -A -o user= | grep -c "^$USER") + 300 )); timeout 300 $PY -m pytest tests/unit/ -q > $SCRATCH/out.txt 2>&1; echo rc=$?)`, then read the file. Baseline: 569 passed, 11 deselected.
- Lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>`; no new errors.
- Every test that touches files uses `tmp_path` and patches `packages.configuration.config.DOWNLOAD_FOLDER` (`docs/architecture.md` § "Testing & regressions"). Never touch `~/Dropbox`.
- Doc edits go in the task whose code makes the old text false.

## Facts the tasks rely on (checked 2026-12-20 against `5f6a2a4`)

- `set_aside(path: Path) -> Path` (`packages/utils/track_files.py:45`, from fix 2) renames to the first free `<name>.leftover[.N]`, never overwrites, logs a WARNING with the size, and lets `OSError` propagate. `.leftover` files stay until the user removes them; fix 2 already sets an existing `.part` aside the same way (`_fetch_mp3`), so "both are set aside" in the Task 1 known-issues edit is true. No code counts `.leftover` files.
- Today: `cleanup_partial_downloads` (non-recursive `iterdir`, returns None) unlinks each `.crdownload`; `ChromeManager.quit()` calls `self.wait_for_downloads_to_complete(DOWNLOAD_FOLDER)` before `driver.quit()`, and that method globs `**/*.crdownload` (recursive) every `DOWNLOAD_CHECK_INTERVAL` until none or `DOWNLOAD_COMPLETION_TIMEOUT` (60 s). It has no other caller. `set_download_path` does the CDP call only `if self.driver:`; its callers catch its exceptions. `_download_path` survives a driver restart on purpose (`_swap_browser` reuses the same song folder). A missing folder means nothing to wait for.
- `setup_song_folder` today catches `Exception`, logs "Error creating song folder", and returns `_download_folder()`. Callers: `karaoke_automator._download_all_tracks_direct_api` (inside `_process_songs`' per-song `except Exception` → song failure "unexpected error: …", line ~259) and `DownloadManager` per track (inside the per-track `except Exception` handlers → the track fails). Both are the honest outcome; no caller change.
- In the findings doc, F22 is the three `FileManager` methods plus the `_finish_run` call; F23 is the `__main__` `finally` glob. "Doc drift found" entries are struck with `~~…~~` plus "(fixed in fix 3)", as fix 2 did.
- `$SCRATCH` = the session scratchpad. Ruff baseline: the touched files are clean today, so "no new errors" means zero. Expected final count: 572 passed (569 + 3 in Task 2 + 1 in Task 3 − 0; Task 1 renames one).
- Task 2's third test patches `packages.configuration.config.DOWNLOAD_FOLDER` (the module the old code imported from), so it proves `quit()` no longer reads it. In the tests, the fake `time.sleep` deletes the `.crdownload` (or raises `AssertionError` in the "never waits" tests), so a wrong implementation fails fast instead of spinning for 60 s.
- Task 1's docstring edit is `_prepare_song_folder` (`karaoke_automator.py:374`). The findings doc's `karaoke_automator.py:290-299` for F10 is stale (it pointed at that function before earlier edits); only in its § "Doc drift found", strike `"No audio is lost" holds only until the next run (F10)` (Task 1 makes it hold).

## Review Focus

1. A `.crdownload` that is a finished track reverted to its temp name survives song start (Task 1 `test_crdownload_is_set_aside_not_deleted`).
2. Exit with a stuck `.crdownload` in *another* song's folder doesn't wait (Task 2 `test_quit_ignores_other_song_folders`).
3. Exit with a live `.crdownload` in the current song folder still waits (Task 2 `test_quit_waits_on_current_song_folder`).
4. A song whose folder can't be created fails as a song, and no track lands in the library root (Task 3).
5. Nothing else calls the deleted methods (Task 4 grep).

---

### Task 1: set `.crdownload` aside at song start (F10)

**Files:** Modify `packages/file_operations/file_manager.py:163-184` (`cleanup_partial_downloads`: `set_aside(child)` instead of `child.unlink()`; docstring: "set aside as `.leftover`, never deleted: a finished track can revert to this name"; summary log "Set aside N stale .crdownload file(s)"); `karaoke_automator.py` `_prepare_song_folder`-area docstring at ~375-382 ("clean up only stale .crdownload files" → "set aside"). Test: `tests/unit/test_song_folders.py:249-268` (rename `test_cleanup_partial_downloads_removes_only_crdownload` → `test_crdownload_is_set_aside_not_deleted`). Docs: `docs/known-issues.md:31-32` (the "leftover `.part`/`.crdownload` stays" gap: both are now set aside as `.leftover` and stay; reword); findings doc § "Doc drift found": strike the F10 item (see Facts).

- [ ] **Step 1:** Change the test: after `cleanup_partial_downloads("Test Song")`, `Piano.mp3.crdownload.leftover` and `Vocal.mp3.crdownload.leftover` exist with their bytes (`b"y" * 50`), no `*.crdownload` remains, the `.mp3` files are untouched. Run; expected FAIL.
- [ ] **Step 2:** Implement (import `set_aside` from `packages.utils.track_files`); keep the per-file `try/except` that logs a warning. Run the suite; expected all pass. Edit docs. Commit `fix: set stale .crdownload files aside instead of deleting them (F10)`.

### Task 2: `quit()` waits only on the current song folder (F17)

**Files:** Modify `packages/browser/chrome_manager.py`: `__init__` sets `self._download_path = None`; `set_download_path` stores `Path(path)` after the CDP call succeeds (inside its `if self.driver:`); `wait_for_downloads_to_complete(download_path, timeout)` globs `"*.crdownload"` (non-recursive); `quit()` calls it with `self._download_path` only when that is not None, and drops the `DOWNLOAD_FOLDER` import. Test: `tests/unit/test_chrome_manager.py`. Docs: `docs/known-issues.md` § "Honest-reporting limits", the signals bullet ("up to 60 s waiting on `.crdownload` files" → "in the current song folder"); `karaoke_automator.py` `__main__` comment "(it can wait up to 60 s for downloads)" stays true.

- [ ] **Step 1: Failing tests** (build a `ChromeManager` the way the existing `test_quit_with_driver` does, with a mock driver. `wait_for_downloads_to_complete` does `import time` inside the method, so patch the module attribute: `monkeypatch.setattr("time.sleep", fake)`):
  - `test_quit_ignores_other_song_folders`: `tmp_path/A/x.mp3.crdownload` exists; `set_download_path(tmp_path/"B")`; `quit()` → the fake sleep is never called; `driver.quit` called once.
  - `test_quit_waits_on_current_song_folder`: `tmp_path/B/x.mp3.crdownload`; `set_download_path(tmp_path/"B")`; the fake sleep deletes the file on its first call → called exactly once.
  - `test_quit_without_download_path_does_not_wait`: no `set_download_path`; a `.crdownload` under a patched `DOWNLOAD_FOLDER` → no sleep.
- [ ] **Step 2:** Run; expected FAIL (first and third).
- [ ] **Step 3:** Implement; run suite; edit docs; commit `fix: quit waits only on the current song folder (F17)`.

### Task 3: no fallback to the library root (F21)

**Files:** Modify `packages/file_operations/file_manager.py:143-161` (`setup_song_folder`: log the error, then `raise`). Test: `tests/unit/test_song_folders.py`.

- [ ] **Step 1: Failing test** `test_setup_song_folder_raises_when_it_cannot_create`: patch `DOWNLOAD_FOLDER` to `tmp_path`; create a *file* named `tmp_path/"Test Song"` (so `mkdir(exist_ok=True)` raises `FileExistsError`) → `pytest.raises(OSError)`; nothing written to `tmp_path` besides that file.
- [ ] **Step 2:** Implement; run suite; commit `fix: a song folder that can't be created fails the song (F21)`.

### Task 4: delete dead cleanup code (F22, F23)

**Files:** Delete `FileManager.final_cleanup_pass`, `_needs_cleanup`, `_extract_track_name` (`file_manager.py` ~464-560; check with `grep -rn "_needs_cleanup\|_extract_track_name\|final_cleanup_pass" packages karaoke_automator.py tests tools` that nothing else calls them — paste the output into the commit message); delete the "Run final cleanup pass" `try` block in `_finish_run` (`karaoke_automator.py:288-293`); delete the "Clean up any temporary files in download directory" block in `__main__`'s `finally` (~1164-1178) and any import it leaves unused (`glob`, maybe `os`: let ruff say). Docs: `docs/investigations/2026-12-19-dead-code-inventory.md:111` add "deleted in fix 3 (2026-12-20)"; `docs/decisions.md` Phase 2 outcome #5 is history (don't edit; the new decision entry in Task 5 supersedes it).

- [ ] **Step 1:** Delete; run suite and ruff; fix any test that called the deleted methods (none expected per the grep). Commit `refactor: delete dead cleanup code (F22, F23)`.

### Task 5: decision entry

- [ ] `docs/decisions.md`: entry "2026-12-20: file safety (Phase 3 fix 3)": decisions 1–5 of the design in one line each with the why; note that the user delegated these calls. Update `CLAUDE.md` test count. Run the `doc-drift` skill on the branch diff. Commit `docs: file safety (fix 3)`.

### After the tasks

Gate 2 (one Fable reviewer, whole branch); smoke one song in scratch-folder mode (any song from `songs.yaml`, user's standing OK 2026-12-20); delete this plan and the design; update the review plan's STATUS line; PR; merge.
