# File safety (Phase 3 fix 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Song start, exit and a folder error can no longer delete a finished track or write it into the wrong folder; dead cleanup code that could rename finished files is removed.

**Architecture:** `FileManager.cleanup_partial_downloads` sets `.crdownload` files aside with the existing `packages/utils/track_files.set_aside`; `ChromeManager` remembers the download path it last set and `quit()` waits only on recently written `.crdownload` files there; `setup_song_folder` raises; three dead methods and two dead cleanup blocks are deleted.

**Tech Stack:** Python 3.14, pytest with `unittest.mock`.

**Spec:** [`2026-12-20-file-safety-design.md`](2026-12-20-file-safety-design.md) (decisions 1–5, with reasons). Findings: `docs/investigations/2026-12-19-codebase-review-findings.md` F10, F17, F21, F22, F23.

## Global Constraints

- Worktree `.claude/worktrees/fix2-direct-api-safety` (reused), branch `feature/fix3-file-safety` from `origin/main` @ `5f6a2a4`.
- `PY=/Users/victorbrilon/Code/kv-downloader/bin/python`, `SCRATCH=/private/tmp/claude-501/s/947590570049/scratchpad` (the session scratchpad). Tests from the worktree root: `(ulimit -u $(( $(ps -A -o user= | grep -c "^$USER") + 300 )); timeout 300 $PY -m pytest tests/unit/ -q > $SCRATCH/out.txt 2>&1; echo rc=$?)`, then read the file. Baseline: 569 passed, 11 deselected.
- Lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>` → `All checks passed!` (the touched files are clean today), plus `ruff check . --statistics` before the PR (REVIEW_PLAN ground rules).
- Tests never touch the real library (`DOWNLOAD_FOLDER` resolves to it under pytest; `docs/architecture.md` § "Testing & regressions"). Patch **both** `packages.configuration.config.DOWNLOAD_FOLDER` (read live by `file_manager._download_folder()`) and `packages.configuration.DOWNLOAD_FOLDER` (the package re-export, which `chrome_manager.quit()` imports today) to `str(tmp_path)`. Never touch `~/Dropbox`.
- Doc edits go in the task whose code makes the old text false; run the `doc-drift` skill (claims about that task's change only) before each code commit. Exception: the `CLAUDE.md` test count is updated once, in Task 5.

## Facts the tasks rely on (checked 2026-12-20 against `5f6a2a4`; line numbers shift after Task 1, so locate by name)

- `set_aside(path: Path) -> Path` (`packages/utils/track_files.py:45`, from fix 2) renames to the first free `<name>.leftover[.N]`, never overwrites, logs a WARNING with the size, and lets `OSError` propagate. Fix 2 already sets an existing `.part` aside the same way (`_fetch_mp3`). `.leftover` files stay until the user removes them; no code counts them, and the legacy detection checks only audio or `.crdownload` suffixes (`endswith`/suffix matches), so it ignores them.
- `cleanup_partial_downloads` today (non-recursive `iterdir`, returns None) unlinks each `.crdownload`.
- `ChromeManager.quit()` today does `from packages.configuration import DOWNLOAD_FOLDER` and `self.wait_for_downloads_to_complete(DOWNLOAD_FOLDER)` inside a `try` whose `except Exception` logs and force-quits (so an exception raised by a fake `time.sleep` is swallowed and can't fail a test: count calls instead). The wait method does `import time` inside itself (so `monkeypatch.setattr("time.sleep", fake)` reaches it), globs `**/*.crdownload` every `DOWNLOAD_CHECK_INTERVAL` (1 s) until none or `DOWNLOAD_COMPLETION_TIMEOUT` (60 s), and has no other caller. `set_download_path` does the CDP call only `if self.driver:`; its one caller (`download_manager.py` `_setup_file_management`) catches its exceptions and calls it before every browser track, so after a headless CAPTCHA swap (same `ChromeManager` instance) the path is set again. Direct-API songs never call it.
- A rename keeps the file's mtime (macOS check 2026-12-20: `touch -t 202601010000 a; mv a b; stat -f %Sm b` → `Jan  1 00:00:00 2026`), so a finished track reverted to `.crdownload` looks old, while Chrome writes a live download continuously.
- `setup_song_folder` today catches `Exception`, logs "Error creating song folder", and returns `_download_folder()`. After the change: the direct-API caller (`karaoke_automator._download_all_tracks_direct_api`) propagates to `_process_songs`' per-song `except Exception` → song failure "unexpected error: …"; the legacy caller (`DownloadManager._setup_file_management`, outside its own `try`) propagates to the automator's per-track `except Exception` handlers → the track fails ("Exception during … download"). Both are honest; no caller change. The only existing test (`test_unit_comprehensive.py:124`) covers the success path.
- Findings doc: F22 = the three `FileManager` methods plus the `_finish_run` call; F23 = the `__main__` `finally` glob. "Doc drift found" items are struck with `~~…~~` plus "(fixed in fix 3)", as fix 2 did.
- Dead-code grep (2026-12-20): `grep -rn "final_cleanup_pass\|_needs_cleanup\|_extract_track_name" packages karaoke_automator.py tests tools` → only `file_manager.py:464,497,499,520,541` and `karaoke_automator.py:292`. After Task 4, `glob` and `os` are unused in `karaoke_automator.py` (their only uses are in the deleted block).
- Expected final count: **574 passed** (569 + 4 in Task 2 + 1 in Task 3; Task 1 rewrites one; Task 4 deletes none).

## Review Focus

1. A `.crdownload` that is a finished track reverted to its temp name survives song start (Task 1 `test_crdownload_is_set_aside_not_deleted`).
2. Exit with a `.crdownload` in *another* song's folder, or in a subfolder, doesn't wait (Task 2 `test_quit_ignores_other_song_folders`).
3. Exit with a live `.crdownload` in the last download folder still waits (Task 2 `test_quit_waits_on_live_download`).
4. Exit with a reverted (old-mtime) `.crdownload` in the last download folder doesn't wait (Task 2 `test_quit_ignores_stale_crdownload`).
5. A song whose folder can't be created fails, and nothing lands in the library root (Task 3).

---

### Task 1: set `.crdownload` aside at song start (F10)

**Files:**
- `packages/file_operations/file_manager.py` `cleanup_partial_downloads`: `set_aside(child)` instead of `child.unlink()` (import from `packages.utils.track_files`); keep the per-file `try/except` warning; docstring: "set aside as `.leftover`, never deleted: a finished track can revert to this name, and a live-looking `.crdownload` would fool the browser path's download detection"; summary log "🧹 Set aside N stale .crdownload file(s) in <song>".
- `karaoke_automator.py` `_prepare_song_folder`: rewrite the whole docstring to match (no "remove", no "waste disk").
- Test: `tests/unit/test_song_folders.py:249-268`, rename `test_cleanup_partial_downloads_removes_only_crdownload` → `test_crdownload_is_set_aside_not_deleted`.
- Docs:
  - `docs/known-issues.md` § "Finished tracks can revert to temp names", the "leftover `.part`/`.crdownload` stays" gap: both are now set aside as `.leftover` and stay;
  - `docs/known-issues.md` § "Direct-API safety limits (fix 2)", the `.leftover` bullet: add "or a `.crdownload` set aside at song start";
  - `docs/architecture.md` "Usable track file" paragraph (lists what is set aside): add `.crdownload` at song start;
  - `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md` § "How to confirm the cause" step 4 note: add the `.crdownload.leftover` case;
  - findings doc § "Doc drift found": strike `"No audio is lost" holds only until the next run (F10)` and the item on `file_manager.py:164` / `karaoke_automator.py:291-296` docstrings.

- [ ] **Step 1:** Change the test: after `cleanup_partial_downloads("Test Song")`, `Piano.mp3.crdownload.leftover` and `Vocal.mp3.crdownload.leftover` exist with their bytes (`b"y" * 50`), no `*.crdownload` remains, the `.mp3` files are untouched. Run it; expected FAIL.
- [ ] **Step 2:** Implement; run the suite (569 passed, 11 deselected, unchanged); ruff; docs; doc-drift; commit `fix: set stale .crdownload files aside instead of deleting them (F10)`.

### Task 2: `quit()` waits only on live downloads in the last download folder (F17)

**Files:**
- `packages/configuration/config.py`: `DOWNLOAD_ACTIVE_WINDOW_S = 30` beside `DOWNLOAD_CHECK_INTERVAL`, comment "a .crdownload modified within this many seconds counts as a live download"; import it in `chrome_manager.py`'s existing `from ..configuration.config import (...)` block (no `__init__.py` change).
- `packages/browser/chrome_manager.py`: `__init__` sets `self._download_path = None`; `set_download_path` stores `Path(path)` right after the CDP call (inside `if self.driver:`); `wait_for_downloads_to_complete(download_path, timeout=…)` counts only `Path(download_path).glob("*.crdownload")` (non-recursive) whose `stat().st_mtime` is within `DOWNLOAD_ACTIVE_WINDOW_S` of `time.time()` (a `FileNotFoundError` between glob and stat skips that file; other `OSError`s propagate); the test file needs `import os` for `os.utime`; `quit()` calls it with `self._download_path` only when that is not None and drops the `DOWNLOAD_FOLDER` import.
- Tests: `tests/unit/test_chrome_manager.py`, four **module-level pytest functions** after the `TestChromeManager` class (it is a `unittest.TestCase`, which can't take `tmp_path`/`monkeypatch`), each with `cm = ChromeManager(headless=True); cm.driver = Mock()`, both `DOWNLOAD_FOLDER` patches (Global Constraints), and a fake sleep `def fake(_): calls.append(1); [f.unlink() for f in tmp_path.rglob("*.crdownload")]`, so a wrong implementation ends after one call instead of spinning.
- Docs: `docs/known-issues.md` § "Honest-reporting limits", signals bullet: "up to 60 s waiting on `.crdownload` files" → "up to 60 s waiting on a `.crdownload` written in the last 30 s in the last browser download's folder"; § "Legacy Selenium fallback timeouts unbounded": add "if Chrome's download path can't be set, a download lands in the library root, which `quit()` doesn't watch (fix 6)".

- [ ] **Step 1: Failing tests:**
  - `test_quit_ignores_other_song_folders`: `tmp_path/A/x.mp3.crdownload` and `tmp_path/B/sub/y.mp3.crdownload` exist; `set_download_path(tmp_path/"B")` → `calls == []`, `driver.quit` called once.
  - `test_quit_waits_on_live_download`: `tmp_path/B/x.mp3.crdownload` (fresh); `set_download_path(tmp_path/"B")` → `calls == [1]`.
  - `test_quit_ignores_stale_crdownload`: `tmp_path/B/x.mp3.crdownload` with `os.utime` set 120 s in the past; `set_download_path(tmp_path/"B")` → `calls == []`.
  - `test_quit_without_download_path_does_not_wait`: no `set_download_path`; `tmp_path/x.mp3.crdownload` (fresh, in the patched `DOWNLOAD_FOLDER`) → `calls == []`.
- [ ] **Step 2:** Run them; expected: ignores_other FAIL, waits_on_live PASS, ignores_stale FAIL, without_path FAIL.
- [ ] **Step 3:** Implement; suite (573 passed); ruff; docs; doc-drift; commit `fix: quit waits only on live downloads in the last download folder (F17)`.

### Task 3: no fallback to the library root (F21)

**Files:** `packages/file_operations/file_manager.py` `setup_song_folder`: log the error, then `raise` (docstring: "Raises OSError when the folder can't be created; never falls back to the library root"). Test: `tests/unit/test_song_folders.py`.

- [ ] **Step 1: Failing test** `test_setup_song_folder_raises_when_it_cannot_create`: patch `DOWNLOAD_FOLDER` (config module) to `tmp_path`; create a *file* `tmp_path/"Test Song"` (so `mkdir(parents=True, exist_ok=True)` raises `FileExistsError`) → `pytest.raises(OSError)`; afterwards `[p.name for p in tmp_path.iterdir()] == ["Test Song"]`. Run; expected FAIL (no raise).
- [ ] **Step 2:** Implement; suite (574 passed); ruff; doc-drift; commit `fix: a song folder that can't be created fails instead of using the library root (F21)`.

### Task 4: delete dead cleanup code (F22, F23)

**Files:** delete `FileManager.final_cleanup_pass`, `_needs_cleanup`, `_extract_track_name` (run the Facts grep first and paste its output into the commit message); the "Run final cleanup pass" `try` block in `_finish_run`; the "Clean up any temporary files in download directory" block in `__main__`'s `finally`; the now-unused `glob` and `os` imports (ruff F401 confirms). Docs:
- `docs/investigations/2026-12-19-dead-code-inventory.md:111`: append "deleted in fix 3 (2026-12-20)";
- `docs/known-issues.md` legacy-naming bullet cites `file_manager.py ~572` (inside the deleted `_extract_track_name`; findings doc says the naming code is `file_manager.py:425`): re-point it by function name;
- findings doc § "Doc drift found": strike the dead-code-inventory stale-line-numbers item if it only concerns line 111, and the `file_manager.py:576` reference if Task 4 makes it wrong (locate by name).
- `docs/decisions.md` Phase 2 outcome #5 is history: don't edit; Task 5's entry supersedes it.

- [ ] **Step 1:** Delete; suite (574 passed); ruff; doc-drift; commit `refactor: delete dead cleanup code (F22, F23)`.

### Task 5: decision entry

- [ ] `docs/decisions.md`: entry "2026-12-20: file safety (Phase 3 fix 3)": the design's decisions 1–5, one line each with the why; the user delegated these calls (2026-12-20); `.crdownload.leftover` files from interrupted browser downloads now pile up like fix 2's `.leftover` files (accepted). Update `CLAUDE.md` test count to 574. Commit `docs: file safety (fix 3)`.

### After the tasks

Gate 2 (one Fable reviewer, whole branch, with the review-package script); smoke one song in scratch-folder mode (any song from `songs.yaml`, user's standing OK 2026-12-20); delete this plan and the design; update the review plan's STATUS line; PR; merge.
