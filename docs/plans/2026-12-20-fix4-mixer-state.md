# Fix 4: mixer state after reload (F9, F19, key-change folders) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No track is saved at the wrong key or without the intro count after a page reload, and a song requested at a non-zero key gets its own folder.

**Architecture:** The browser path reads the live mixer state (`window.mixer`) right before each browser download and re-applies key and intro count when a reload reset them; it fails the track if the state still doesn't match. The direct path checks the captured `precount` and re-enables it once, else sends the song to the browser. One helper names the song folder, adding ` (+N)` for a non-zero key.

**Tech Stack:** Python 3.14, Selenium, pytest with `unittest.mock`.

**Branch/worktree:** `feature/fix4-mixer-state`, worktree `.claude/worktrees/fix2-direct-api-safety` (reused).

**Spec:** this plan. Sources it argues from:
- Findings F9, F19, F12 (its key part) and fix-order items 4 and 7: `docs/investigations/2026-12-19-codebase-review-findings.md`.
- Decision "A changed `key` is a separate download": `docs/decisions.md`, 2026-12-19 "Phase 3 outcome", item 2.
- User choices 2026-12-20 (this session): a key change gets a **folder suffix**; when key/intro count can't be confirmed before a browser download, **fail the track**.
- Mixer facts: `docs/site-flow/2026-05-09-mixer-state-capture.md` (a reload resets `pitch` to 0 and `precount` to the page default; rule: read live).

## Background (what the code does today)

- `_setup_mixer_controls(song, song_key)` (`karaoke_automator.py:352-363`) runs once per song, before downloads. It calls `track_manager.ensure_intro_count_enabled(url)` (clicks `#precount` if unchecked; returns bool; catches its own exceptions) and, for key ≠ 0, `track_manager.adjust_key(url, key)` (reads the current key from the `.pitch` DOM, assumes 0 if unreadable, clicks up/down the difference; returns True even when the final value differs — finding F14, left to fix 6). `adjust_key(url, 0)` returns True without doing anything. Neither navigates when `driver.current_url == url`.
- Later navigations reset the page: `verify_song_access` after a mid-song Fastly challenge (`karaoke_automator.py:538`; seen in the 2026-12-20 *Tush* smoke log, followed by browser downloads with no re-setup), `_swap_browser` (`:160-171`), and a Tier 2 retry of an earlier song (`_retry_all_failures`, `:935`), whose helpers call `driver.get(song_url)` when `current_url != song_url` (`track_manager.py:257` `_navigate_to_song_if_needed`, `:485`, `:543`; `download_manager.py:290`). These are strict string compares; the same compare already runs before every solo, so the new check adds no new reload.
- `download_current_mix` (`download_manager.py:218`) ignores `key_adjustment`.
- The direct path sets `pitch` from the song key (`karaoke_automator.py:423`) but takes `precount` from the page (`session_capture.py:226-232`). `capture_session(driver, song_url)` reloads when the URL string differs (`session_capture.py:194-196`), after the intro count was set; nothing checks `precount == "1"`. Its `CaptureError` branch (`karaoke_automator.py:408-416`) downloads every track via `_download_single_track` and returns.
- Song folder name: `song.get('name') or self.download_manager.extract_song_folder_name(song['url'])` at `karaoke_automator.py:374`, `:443`, `:718`, `:748`; `song_folder=song.get('name')` passed to `download_current_mix` at `:688`, `:880`. `song['key']` is an `int` after `config_manager._validate_key_value`; tests and retries read it with `song.get('key', 0)`. `sanitize_filesystem_name` keeps spaces, `(`, `)`, `+`, `-`.
- `window.mixer` exposes top-level `pitch` and `precount` and `parameters.precount` (int `1` in `logs/probe_mixer_state.json`, primary checkout). `parameters.precount` is what `session_capture._read_live_precount` already reads. That `window.mixer.pitch` holds the current key in semitones is **unverified live**; the smoke run confirms it.

## Global Constraints

- The intro count is always wanted: expected live precount is the string `"1"`.
- Expected key: `song.get('key', 0)` (int, -12..+12; 0 = no change).
- Folder name: unchanged when key is 0; `f"{base} ({key:+d})"` otherwise, e.g. `Tush (+2)`, `Tush (-3)`.
- Stats, progress and summary keep using `song['name']`; only the folder changes.
- Tests reaching track-file code patch both `packages.configuration.config.DOWNLOAD_FOLDER` and `packages.configuration.DOWNLOAD_FOLDER` (`docs/architecture.md` § "Testing & regressions").
- Commands, from the worktree: tests `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q` (baseline: 574 passed, 11 deselected); lint `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>` must not add findings over `main` (the repo isn't `ruff format`-clean; format only new files).

## Review Focus

1. Key-0 song after a reload: only precount is re-applied; it never fails because `pitch` is unreadable. Task 2.
2. `window.mixer` missing or the JS read raising: `read_mixer_state` returns `(None, None)`, never raises (except Chrome gone); the track fails with `MIXER_STATE_REASON`. Tasks 1, 2.
3. Tier 2 retry of song A after song B: the check reads A's URL (navigating there) and re-applies A's key. Task 2.
4. Existing tests through `make_automator()` keep passing (default read `("1", 0)`); existing direct-path tests whose `ctx.template_params` lacks `precount` get `"precount": "1"` added (`tests/unit/test_basket_timeout_fallback.py` `_run`, `tests/unit/test_bot_challenge.py:215`). Tasks 2, 3.
5. Re-run of a key-0 song already on disk still skips (folder unchanged). Task 4.

## Accepted limits (go to `docs/known-issues.md` in Task 5)

- A key-0 song whose page still shows a non-zero key (same URL listed twice at different keys, no reload between) fails its browser tracks: `adjust_key(url, 0)` does nothing. Loud, not silent.
- Retry tiers record their own generic reason ("browser retry failed"), not `MIXER_STATE_REASON`; the log line from `_ensure_mixer_state` names the cause.
- Existing key-changed downloads in plain folders are not migrated (no song sets a key today).

---

### Task 1: `TrackManager.read_mixer_state`

**Files:**
- Modify: `packages/track_management/track_manager.py` (new method right after `ensure_intro_count_enabled`)
- Test: `tests/unit/test_mixer_state.py` (new)

**Interfaces:**
- Produces: `TrackManager.read_mixer_state(self, song_url: str) -> tuple[str | None, int | None]`, `(precount, pitch)`.
  - First `self._navigate_to_song_if_needed(song_url)` (it catches its own wait timeout).
  - One `execute_script`: `return window.mixer ? {precount: (window.mixer.parameters && window.mixer.parameters.precount !== undefined) ? String(window.mixer.parameters.precount) : null, pitch: (typeof window.mixer.pitch === 'number' || typeof window.mixer.pitch === 'string') ? Number(window.mixer.pitch) : null} : null;`
  - pitch → `int` when it is a finite whole number (Selenium may return `2.0`); otherwise `None`.
  - `None` result or any exception → `(None, None)`, logged at WARNING; `InvalidSessionIdException`/`NoSuchWindowException` re-raised (as `solo_track` does).

- [ ] **Step 1: Write the failing tests.** `tm = TrackManager(driver, Mock())` (args: driver, wait), `URL = "https://example.com/song.html"`, `driver = Mock(current_url=URL)`:
  - `test_reads_precount_and_pitch`: script returns `{"precount": "1", "pitch": 2}` → `("1", 2)`.
  - `test_float_pitch_becomes_int`: pitch `2.0` → `2`; pitch `1.5` → `None`.
  - `test_missing_mixer_returns_none_pair`: returns `None` → `(None, None)`.
  - `test_js_error_returns_none_pair`: raises `JavascriptException` → `(None, None)`.
  - `test_chrome_gone_is_reraised`: raises `InvalidSessionIdException` → raises.
  - `test_navigates_when_on_another_page`: `current_url = "https://example.com/other.html"`, `patch("packages.track_management.track_manager.WebDriverWait")` → `driver.get` called once with `URL`; use a `Mock()` parent with `attach_mock` (or `driver.method_calls` order) to assert `get` precedes `execute_script`.
- [ ] **Step 2: Run** `.../bin/python -m pytest tests/unit/test_mixer_state.py -q` → FAIL (no attribute).
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: read live mixer key and intro count (fix 4)`.

### Task 2: re-apply mixer state before every browser download

**Files:**
- Modify: `karaoke_automator.py`: module constant `MIXER_STATE_REASON = "key or intro count not set on the page"`; new `_ensure_mixer_state`; calls in `_download_single_track` and `_attempt_track_download`.
- Modify: `tests/automator_helpers.py`: in `make_automator`, `a.track_manager.read_mixer_state.return_value = ("1", 0)`.
- Test: `tests/unit/test_mixer_state.py`

**Interfaces:**
- Consumes: `read_mixer_state` (Task 1); `_setup_mixer_controls(song, song_key)` (existing).
- Produces: `KaraokeVersionAutomator._ensure_mixer_state(self, song) -> bool`:
  - `key = song.get('key', 0)`; `ok(p, k) = p == "1" and (k == key if key != 0 else k in (None, 0))`.
  - Read; log INFO `🎛️ mixer state for '<song name>': intro count=<p>, key=<k>` (every call: the smoke run reads it).
  - Not ok → WARNING `🎛️ mixer state reset (intro count=<p>, key=<k>; want 1, <key:+d>) — setting it again`, call `self._setup_mixer_controls(song, key)`, read again (log the INFO line again), return its `ok`; on a second miss log ERROR `❌ key or intro count still wrong ...`.
- Wiring:
  - `_download_single_track`: after `record_track_start`, before `ensure_only_track_active`. On `False`: same as the existing "Failed to solo track" branch (`karaoke_automator.py:703-708`) with `MIXER_STATE_REASON` instead of `"Failed to solo track"`: progress `'failed'`, `stats.record_track_completion(song['name'], track_name, success=False, error_message=MIXER_STATE_REASON)`, `_record_failed_download(song, track, MIXER_STATE_REASON)`; return `False`.
  - `_attempt_track_download`: after the progress `'isolating'` update, before `ensure_only_track_active`. On `False`: progress `'failed'` (if `self.progress`), return `False` (callers record as today).

- [ ] **Step 1: Write the failing tests** (`a = make_automator()`; `a._setup_mixer_controls = Mock()`; sequenced reads via `a.track_manager.read_mixer_state.side_effect = [...]`; song dicts like `{"name": "Tush", "url": "https://example.com/tush", "key": 2}`; tracks like `tests.automator_helpers.BASS`; `DOWNLOAD_FOLDER` patched to `tmp_path` in both places):
  - `test_matching_state_skips_setup`: key 0, `("1", 0)` → `True`; setup not called.
  - `test_reset_precount_is_reapplied`: key 0, `[("0", 0), ("1", 0)]` → `True`; setup called once with `(song, 0)`.
  - `test_reset_key_is_reapplied`: key 2, `[("1", 0), ("1", 2)]` → `True`; setup called with `(song, 2)`.
  - `test_still_wrong_after_setup_fails`: key 2, `[("1", 0), ("1", 0)]` → `False`.
  - `test_key_zero_tolerates_unreadable_pitch`: key 0, `("1", None)` → `True`; no setup.
  - `test_key_zero_stale_pitch_is_a_mismatch`: key 0, `[("1", 2), ("1", 2)]` → `False`.
  - `test_unreadable_state_with_key_fails`: key 2, `[(None, None), (None, None)]` → `False`.
  - `test_browser_download_not_attempted_on_mismatch`: `a._ensure_mixer_state = Mock(return_value=False)`; `_download_single_track(song, BASS, 0)` returns `False`; `download_manager.download_current_mix` and `track_manager.ensure_only_track_active` not called; `a.failed_downloads[0]['reason'] == MIXER_STATE_REASON`.
  - `test_retry_checks_state_for_its_own_song`: `_attempt_track_download(song_key2, BASS, 2)` with reads `[("1", 0), ("1", 0)]` → `read_mixer_state` called with `song_key2['url']`; returns `False`; `download_current_mix` not called.
- [ ] **Step 2: Run** the file → FAIL.
- [ ] **Step 3: Implement**; update `make_automator`.
- [ ] **Step 4: Run** the whole unit suite → all PASS.
- [ ] **Step 5: Commit** `fix: re-apply key and intro count before browser downloads (F9)`.

### Task 3: direct path checks the captured intro count

**Files:**
- Modify: `karaoke_automator.py` `_download_all_tracks_direct_api`, right after the first `capture_session` succeeds and before `ctx.template_params['pitch'] = ...`.
- Modify tests: `tests/unit/test_basket_timeout_fallback.py` (`_run`'s `ctx` gets `"precount": "1"`; new tests), `tests/unit/test_bot_challenge.py:215` (`"precount": "1"`).

**Interfaces:**
- If `ctx.template_params.get('precount') != "1"` (a missing key counts as off): WARNING, `self.track_manager.ensure_intro_count_enabled(song['url'])`, then `ctx = capture_session(self.driver, song['url'])` once more. If that raises `CaptureError` or its precount is still not `"1"`: ERROR, then take the existing `CaptureError` route (every track through `_download_single_track` with `BETWEEN_TRACKS_PAUSE`, return); write it so both causes share that one block. Task 2's check then re-applies state per track.

- [ ] **Step 1: Write the failing tests** (extend `_run` to accept a list of contexts as `capture_session`'s `side_effect`; `a.track_manager.ensure_intro_count_enabled` is a Mock):
  - `test_precount_on_captures_once`: precount `"1"` → capture called once; `ensure_intro_count_enabled` not called.
  - `test_precount_off_is_reenabled_and_recaptured`: `"0"` then `"1"` → `ensure_intro_count_enabled` called once; capture twice; `_download_single_track_direct_api` called for every track.
  - `test_precount_still_off_moves_song_to_browser`: `"0"` twice → `_download_single_track_direct_api` not called; `_download_single_track` called for each track in order.
  - `test_recapture_error_moves_song_to_browser`: `"0"` then `CaptureError` → same as above.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the unit suite → PASS.
- [ ] **Step 5: Commit** `fix: direct-API requires intro count on after capture (F19)`.

### Task 4: a non-zero key gets its own song folder

**Files:**
- Modify: `karaoke_automator.py`: new `_song_folder_name(self, song) -> str`; use it at the six sites in Background (find them with `grep -n "song.get('name')" karaoke_automator.py`; line numbers will have moved).
- Modify: `README.md` (`:136` says filenames show the key: replace with the folder suffix, e.g. `Tush (+2)/`), `docs/decisions.md` (new 2026-12-20 entry "Fix 4: key folders and fail-closed mixer check": folder suffix, fail-closed check, why; completes 2026-12-19 Phase 3 outcome item 2).
- Test: `tests/unit/test_key_folders.py` (new)

**Interfaces:**
- `_song_folder_name(song)`: `base = song.get('name') or self.download_manager.extract_song_folder_name(song['url'])`; `key = song.get('key', 0)`; return `base` if `key == 0` else `f"{base} ({key:+d})"`. Behaviour for unnamed songs is unchanged (`download_current_mix` derives the same base today when passed `None`).

- [ ] **Step 1: Write the failing tests** (`make_automator()`, `DOWNLOAD_FOLDER` patched to `tmp_path` in both places, `tests.automator_helpers.write_track` for usable MP3s):
  - `test_key_zero_folder_is_song_name`: `{"name": "Tush", "key": 0}` → `"Tush"`.
  - `test_key_suffix`: key 2 → `"Tush (+2)"`; key -3 → `"Tush (-3)"`.
  - `test_key0_track_does_not_count_for_key2_song`: `tmp_path/"Tush"/"Bass.mp3"` written → `_track_file_already_exists({"name": "Tush", "url": ..., "key": 2}, "Bass")` is `False`; after writing `tmp_path/"Tush (+2)"/"Bass.mp3"` it is `True`.
  - `test_browser_download_uses_key_folder`: key 2, `read_mixer_state.return_value = ("1", 2)`, `solo_track` True → `download_current_mix` called with `song_folder="Tush (+2)"`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**; edit README and decisions.
- [ ] **Step 4: Run** unit suite and ruff on touched files → PASS.
- [ ] **Step 5: Commit** `feat: separate song folder per key (F12 key part)`.

### Task 5: docs, gate 2, smoke, merge

- [ ] Doc-drift check (`doc-drift` skill), only claims about changed code: `docs/architecture.md` (mixer setup / fallback chain), `docs/site-flow/2026-05-09-mixer-state-capture.md` (`window.mixer.pitch` read live; "verified" only after the smoke), findings doc (F9, F19 and F12's key part: fixed in this PR), `docs/known-issues.md` (the Accepted limits above).
- [ ] Gate 2 per `docs/plans/2026-12-19-REVIEW_PLAN.md` § Review gates: one Fable reviewer on the branch diff; fix Critical/Important or reject with evidence; one re-review via `SendMessage`.
- [ ] Smoke per `docs/validation/smoke-test-recipe.md` (user OK 2026-12-20: any `songs.yaml` song at key +2, scratch-folder mode). Pick a song with ≤ 8 tracks that has a finished key-0 folder in `~/Dropbox/New_Song_Tracks/`; scratch one-song YAML with `key: 2`; `SMOKE_DOWNLOAD_FOLDER` = a new scratchpad folder; `SMOKE_BROWSER_ONLY=1`, so every track goes through `_ensure_mixer_state`. PASS when:
  - folder `<name> (+2)` holds N/N `.mp3`, no temp files 60 s after; success line; exit 0;
  - every track's log has `mixer state for '<name>': intro count=1, key=2` (this confirms `window.mixer.pitch`); if it shows `key=None`/`0` while the first setup logged `✅ Key successfully adjusted to: +2`, stop: Task 1's JS field is wrong, find the live key field before merging;
  - `tools/audio_check.py match` against the key-0 folder: informational only (it compares loudness envelopes, which a pitch shift barely changes, so it can't confirm the key);
  - the key itself by ear: ask the user to compare one pitched track (e.g. Bass) with the key-0 file; if they decline, report the audible key as NOT TESTED.
  - Not covered live, by design: a mid-song reload (unit tests only) and the direct path at +2 (NOT TESTED unless a default-mode run gets past Fastly).
- [ ] Delete this plan; update the STATUS line of `docs/plans/2026-12-19-REVIEW_PLAN.md` and `HANDOFF.md`; PR; merge.
