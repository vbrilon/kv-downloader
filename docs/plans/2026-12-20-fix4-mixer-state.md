# Fix 4: mixer state after reload (F9, F19, key-change folders) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No track is saved at the wrong key or without the intro count after a page reload, and a song requested at a non-zero key gets its own folder.

**Architecture:** The browser path reads the live mixer state (`window.mixer`) right before each browser download and re-applies key and intro count when a reload reset them; it fails the track if the state still doesn't match. The direct path checks the captured `precount` and re-enables it once, else sends the song to the browser. A single helper names the song folder, adding ` (+N)` for a non-zero key.

**Tech Stack:** Python 3.14, Selenium, pytest with mocks.

**Spec:** this plan. Sources it argues from:
- Findings F9, F19 and fix-order items 4 and 7: `docs/investigations/2026-12-19-codebase-review-findings.md`.
- Decision "A changed `key` is a separate download": `docs/decisions.md` (2026-12-19 Phase 3 outcome, item 2).
- User choices 2026-12-20 (this session): folder suffix for a key change; fail the track when key/intro count can't be confirmed.
- Mixer state facts: `docs/site-flow/2026-05-09-mixer-state-capture.md` (a reload resets `pitch` to 0 and `precount` to the page default; "read it live").

## Background (what the code does today)

- `_setup_mixer_controls` (`karaoke_automator.py:352-363`) runs once per song, before downloads.
- Later navigations reset the page: `verify_song_access` after a mid-song Fastly challenge (`karaoke_automator.py:538`; seen in the 2026-12-20 *Tush* smoke log, followed by browser downloads without a re-setup), `_swap_browser` (`:160-171`), and a Tier 2 retry of an earlier song, whose helpers call `driver.get(song_url)` when the URL differs (`track_manager.py:257`, `:485`, `:543`; `download_manager.py:290`).
- The browser download (`download_current_mix`, `download_manager.py:218`) ignores `key_adjustment`.
- The direct path overrides `pitch` with the song key (`karaoke_automator.py:423`) but takes `precount` from the page (`session_capture.py:226-232`); `capture_session` reloads the page when the URL string differs (`session_capture.py:194-196`), after the intro count was set. Nothing checks `precount == "1"`.
- The song folder name is `song.get('name') or extract_song_folder_name(url)` at `karaoke_automator.py:374`, `:443`, `:718`, `:748`, and `song_folder=song.get('name')` at `:688`, `:880`. `song['key']` is already an `int` (`config_manager._validate_key_value`).
- `window.mixer` exposes top-level `pitch` and `precount` and `parameters.precount` (`logs/probe_mixer_state.json` in the primary checkout, key list `top_keys`). That `window.mixer.pitch` holds the current key in semitones is **unverified live**; the smoke run confirms it (see Task 1 and Smoke).

## Global Constraints

- The intro count is always wanted: the expected live precount is the string `"1"`.
- The expected key is `song['key']` (int, -12..+12; 0 = no change).
- Folder name: `song['name']` when key is 0 (unchanged from today); `f"{song['name']} ({key:+d})"` otherwise, e.g. `Tush (+2)`, `Tush (-3)`.
- Stats, progress and summary keep using `song['name']` (only the folder changes).
- Unit tests that reach track-file code patch `DOWNLOAD_FOLDER` (`docs/architecture.md` § "Testing & regressions").
- Commands from inside the worktree: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`, `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <files>`.

## Review Focus

1. Song at key 0 after a reload: only precount is re-applied; a key-0 song must never fail because `pitch` can't be read (a reload resets it to 0 anyway). Test in Task 2.
2. `window.mixer` missing or the JS read raising: `read_mixer_state` returns `(None, None)`, never raises; the track fails with a clear reason (key ≠ 0 or precount unreadable). Tests in Tasks 1 and 2.
3. Tier 2 retry of song A after song B was processed: the page is on B, so the check navigates to A and re-applies A's key. Test in Task 2 (`_attempt_track_download`).
4. Existing tests that call `_download_single_track`/`_attempt_track_download` through `make_automator()` must keep passing: its `track_manager` is a `MagicMock`, so `make_automator` sets `read_mixer_state.return_value = ("1", 0)`. Task 2.
5. Re-run of a key-0 song already on disk: folder name unchanged, so it still skips. Test in Task 4.

---

### Task 1: `TrackManager.read_mixer_state`

**Files:**
- Modify: `packages/track_management/track_manager.py` (new method next to `ensure_intro_count_enabled`)
- Test: `tests/unit/test_mixer_state.py` (new)

**Interfaces:**
- Produces: `TrackManager.read_mixer_state(self, song_url: str) -> tuple[str | None, int | None]` — `(precount, pitch)`. Navigates to `song_url` first via `self._navigate_to_song_if_needed(song_url)` (waits for track elements). Reads in one `execute_script`: `return window.mixer ? {precount: (window.mixer.parameters && window.mixer.parameters.precount !== undefined) ? String(window.mixer.parameters.precount) : null, pitch: (window.mixer.pitch !== undefined && window.mixer.pitch !== null) ? Number(window.mixer.pitch) : null} : null;`. Returns `(None, None)` on `None` result or any exception except `InvalidSessionIdException`/`NoSuchWindowException` (re-raised, like `solo_track`). A non-integer pitch → `None`.

- [ ] **Step 1: Write the failing tests** (`TrackManager(Mock(), Mock())`, `driver.current_url = URL`):
  - `test_reads_precount_and_pitch`: `execute_script` returns `{"precount": "1", "pitch": 2}` → `("1", 2)`.
  - `test_missing_mixer_returns_none_pair`: returns `None` → `(None, None)`.
  - `test_js_error_returns_none_pair`: raises `JavascriptException` → `(None, None)`.
  - `test_chrome_gone_is_reraised`: raises `InvalidSessionIdException` → raises.
  - `test_navigates_when_on_another_page`: `current_url` = other URL → `driver.get` called with `URL` before `execute_script`.
- [ ] **Step 2: Run** `.../bin/python -m pytest tests/unit/test_mixer_state.py -q` — expect FAIL (no attribute).
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** — expect PASS.
- [ ] **Step 5: Commit** `feat: read live mixer key and intro count (fix 4)`.

### Task 2: re-apply mixer state before every browser download

**Files:**
- Modify: `karaoke_automator.py` — new `_ensure_mixer_state`; call it in `_download_single_track` (`:657`) and `_attempt_track_download` (`:852`) after `_set_aside_unusable_track` / the existing-file skip and `record_track_start`, before `ensure_only_track_active`.
- Modify: `tests/automator_helpers.py` — `a.track_manager.read_mixer_state.return_value = ("1", 0)`.
- Test: `tests/unit/test_mixer_state.py`

**Interfaces:**
- Consumes: `read_mixer_state` (Task 1); existing `_setup_mixer_controls(song, song_key)`.
- Produces: `KaraokeVersionAutomator._ensure_mixer_state(self, song) -> bool`. Rule: `ok = precount == "1" and (pitch == key if key != 0 else pitch in (None, 0))`. For key 0 an unreadable pitch is fine (a reload resets it to 0), but a non-zero pitch is a stale key and a mismatch. If not ok: log a warning naming the read values and the expected ones, call `_setup_mixer_controls(song, key)`, read again, return the second `ok`. Logs an error when the second read still fails.
- On `False`: the track is not downloaded. `_download_single_track` marks progress `failed`, calls `stats.record_track_completion(..., success=False, error_message=MIXER_STATE_REASON)` and `_record_failed_download(song, track, MIXER_STATE_REASON)`; `_attempt_track_download` marks progress `failed`, returns `False` (Tier 1/2 record the failure as today). `MIXER_STATE_REASON = "key or intro count not set on the page"` (module constant).

- [ ] **Step 1: Write the failing tests** (`make_automator()`, `DOWNLOAD_FOLDER` patched to `tmp_path`):
  - `test_matching_state_skips_setup`: read `("1", 0)`, key 0 → `True`, `_setup_mixer_controls` not called.
  - `test_reset_precount_is_reapplied`: reads `[("0", 0), ("1", 0)]` → `True`, setup called once with `(song, 0)`.
  - `test_reset_key_is_reapplied`: song key 2, reads `[("1", 0), ("1", 2)]` → `True`.
  - `test_still_wrong_after_setup_fails`: key 2, reads `[("1", 0), ("1", 0)]` → `False`.
  - `test_key_zero_tolerates_unreadable_pitch`: key 0, read `("1", None)` → `True`, no setup.
  - `test_unreadable_state_with_key_fails`: key 2, reads `(None, None)` twice → `False`.
  - `test_browser_download_not_attempted_on_mismatch`: `_ensure_mixer_state` → `False`; `_download_single_track` returns `False`, `download_manager.download_current_mix` not called, `failed_downloads[0]['reason'] == MIXER_STATE_REASON`.
  - `test_retry_rechecks_state_for_its_own_song`: `_attempt_track_download(song_a_key2, track, 2)` calls `read_mixer_state(song_a['url'])` before `ensure_only_track_active`; on `False` returns `False` without `download_current_mix`.
- [ ] **Step 2: Run** the file — expect FAIL.
- [ ] **Step 3: Implement** per Interfaces; update `make_automator`.
- [ ] **Step 4: Run** the whole unit suite — expect all PASS (count = baseline 574 + new).
- [ ] **Step 5: Commit** `fix: re-apply key and intro count before browser downloads (F9)`.

### Task 3: direct path checks the captured intro count

**Files:**
- Modify: `karaoke_automator.py` `_download_all_tracks_direct_api` (`:391`), right after `capture_session` succeeds.
- Test: `tests/unit/test_basket_timeout_fallback.py` (reuse `_automator`/`_run` pattern; add a `precount` to `template_params`).

**Interfaces:**
- If `ctx.template_params.get('precount') != "1"`: log a warning, call `self.track_manager.ensure_intro_count_enabled(song['url'])`, capture again once. If the new `precount` is still not `"1"` (or the recapture raises `CaptureError`): log an error and set `song_on_browser = True` before the loop, so every track uses `_download_single_track` (whose Task 2 check re-applies the state).

- [ ] **Step 1: Write the failing tests:**
  - `test_precount_off_is_reenabled_and_recaptured`: capture returns precount `"0"` then `"1"` → `ensure_intro_count_enabled` called once, capture called twice, direct path used.
  - `test_precount_still_off_moves_song_to_browser`: `"0"` twice → `_download_single_track_direct_api` never called; every track through `_download_single_track`.
  - `test_precount_on_captures_once`: `"1"` → capture once, no `ensure_intro_count_enabled`.
- [ ] **Step 2: Run** — expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the unit suite — PASS.
- [ ] **Step 5: Commit** `fix: direct-API requires intro count on after capture (F19)`.

### Task 4: a non-zero key gets its own song folder

**Files:**
- Modify: `karaoke_automator.py` — new `_song_folder_name(self, song) -> str`; use it at the six call sites listed in Background.
- Modify: `README.md` (`:136` claims filenames show the key; describe the folder suffix instead), `docs/decisions.md` (new 2026-12-20 entry: folder suffix chosen; fail-closed mixer check; supersedes nothing, completes Phase 3 outcome item 2).
- Test: `tests/unit/test_song_folders.py`

**Interfaces:**
- `_song_folder_name(song)`: base = `song.get('name') or self.download_manager.extract_song_folder_name(song['url'])`; key = `song.get('key', 0)`; return base if key == 0 else `f"{base} ({key:+d})"`.

- [ ] **Step 1: Write the failing tests:**
  - `test_key_zero_folder_is_song_name`: `"Tush"`.
  - `test_positive_key_folder_suffix`: key 2 → `"Tush (+2)"`; key -3 → `"Tush (-3)"`.
  - `test_existing_key0_track_does_not_skip_key2_song`: `Tush/Bass.mp3` on disk (usable), song key 2 → `_track_file_already_exists(song, "Bass")` is `False`; with `Tush (+2)/Bass.mp3` it is `True`.
  - `test_browser_download_uses_key_folder`: `_download_single_track` passes `song_folder="Tush (+2)"` to `download_current_mix`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement**, edit README and decisions.
- [ ] **Step 4: Run** unit suite and ruff on touched files — PASS.
- [ ] **Step 5: Commit** `feat: separate song folder per key (F12 key part)`.

### Task 5: docs, gate 2, smoke, merge

- [ ] Doc-drift check (`doc-drift` skill) on the claims about changed code: `docs/architecture.md` (mixer setup / fallback chain), `docs/site-flow/2026-05-09-mixer-state-capture.md` (add: `window.mixer.pitch` read live — mark verified only after the smoke run), findings doc (mark F9, F19 fixed), `docs/known-issues.md`.
- [ ] Gate 2: one Fable reviewer on the branch; fix Critical/Important; one re-review.
- [ ] Smoke (user OK given 2026-12-20: any `songs.yaml` song at key +2, scratch folder, per `docs/validation/smoke-test-recipe.md`): scratch one-song YAML with `key: 2`. PASS when: folder is `<name> (+2)`; all tracks present; log shows `read_mixer_state` pitch `2` before browser downloads (confirms `window.mixer.pitch`); audio of a track differs from the key-0 reference (the audio check reports no match against the user's existing key-0 folder). If `pitch` reads `None`/`0` while the UI shows +2, stop: Task 1's JS read is wrong; find the live key field before merging.
- [ ] Delete this plan, update the review plan STATUS line and `HANDOFF.md`, PR, merge.
