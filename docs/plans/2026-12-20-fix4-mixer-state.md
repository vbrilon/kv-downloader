# Fix 4: mixer state after reload (F9, F19, key-change folders) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No track is saved at the wrong key or without the intro count after a page reload, and a song requested at a non-zero key gets its own folder.

**Architecture:** The browser path reads the live mixer state (`window.mixer`) right before each browser download; on a mismatch it reloads the page, sets key and intro count again, and reads again; if it still doesn't match it fails the track. The direct path stops trusting the page for `precount` and sends `"1"` itself, the way it already sends `pitch`. Until a direct-API render at a non-zero key is verified live, songs with `key != 0` use the browser path. One helper names the song folder (` (+N)` suffix for a non-zero key), and the browser path's stats keep the song's name.

**Tech Stack:** Python 3.14, Selenium, pytest with `unittest.mock`.

**Branch/worktree:** `feature/fix4-mixer-state`, worktree `.claude/worktrees/fix2-direct-api-safety` (reused).

**Spec:** this plan. Sources it argues from:
- Findings F9, F19, F12 (its key part) and fix-order items 4 and 7: `docs/investigations/2026-12-19-codebase-review-findings.md`.
- Decision "A changed `key` is a separate download": `docs/decisions.md`, 2026-12-19 "Phase 3 outcome", item 2.
- User choices 2026-12-20 (this session): a key change gets a **folder suffix**; when key/intro count can't be confirmed before a browser download, **fail the track**.
- Mixer facts: `docs/site-flow/2026-05-09-mixer-state-capture.md` (a reload resets `pitch` to 0 and `precount` to the page default; rule: read live).
- Gate 1 review (3 Fable reviewers, 2026-12-20): all findings accepted; folded in below.

## Background (what the code does today)

- `_setup_mixer_controls(song, song_key)` (`karaoke_automator.py:352-363`) runs once per song. It calls `track_manager.ensure_intro_count_enabled(url)` (clicks `#precount` if unchecked; returns bool; catches its own exceptions; returns False when the checkbox is absent) and, for key ≠ 0, `track_manager.adjust_key(url, key)` (reads the current key from the `.pitch` DOM, assumes 0 if unreadable, clicks the difference; returns True even on a final mismatch, F14, left to fix 6). `adjust_key(url, 0)` returns True and does nothing.
- Every song starts with a fresh page load (`get_available_tracks` → `verify_song_access` → unconditional `driver.get`, `track_manager.py:75`).
- Later navigations reset the page: `verify_song_access` after a mid-song Fastly challenge (`karaoke_automator.py:539`; seen in the 2026-12-20 *Tush* smoke log, followed by browser downloads with no re-setup), `_swap_browser` (`:160-171`), and a Tier 2 retry of an earlier song (`_retry_all_failures`, call at `:960`), whose helpers `driver.get(song_url)` when `current_url != song_url` (`track_manager.py:257`, `:485`, `:543`, `:636`, `:712`; `download_manager.py:290`). These are strict string compares already run before every solo; the new check adds no new navigation when the URL matches.
- `download_current_mix` (`download_manager.py:218`) ignores `key_adjustment`, and takes its **stats song name from the folder**: `song_name = song_folder` (`:75`), and the monitor thread uses `song_path.name` (`:461`, `:467`). `StatsReporter` drops a completion whose song name it doesn't know (`stats_reporter.py:97-100`).
- The direct path sets `pitch` from the song key (`karaoke_automator.py:422`) but takes `precount` from the page (`session_capture.py:226-232`); `capture_session` reloads when the URL string differs (`session_capture.py:194-196`). Nothing checks `precount`. No live direct-API render at pitch ≠ 0 has ever been recorded.
- Song folder name: `song.get('name') or self.download_manager.extract_song_folder_name(song['url'])` at `karaoke_automator.py:374`, `:443`, `:718`, `:748`; `song_folder=song.get('name')` at `:688`, `:880` (`grep -n "song.get('name')" karaoke_automator.py` → exactly these six). `sanitize_filesystem_name` keeps spaces, `(`, `)`, `+`, `-`.
- `window.mixer` (probes in the primary checkout's `logs/probe_mixer_state.json`, `probe_mixer_internals.json`): top-level `pitch` is int `0` on a fresh page; `parameters.precount` is int `1` or `0` (checkbox handler `mixer.setPrecount(this.checked ? 1 : 0)`). That `mixer.pitch` follows the key buttons is **unverified live**; smoke run A confirms it. The mixer builds asynchronously (`session_capture._read_mixer_tracks` polls up to 10 s).

## Global Constraints

- Intro count always wanted: expected live precount `"1"`, unless the page has no `#precount` checkbox (then precount is not checked).
- Expected key: `song.get('key', 0)` (int, -12..+12; 0 = no change). It is the only source for the check; the `song_key` argument passed around is ignored by it.
- Folder name: unchanged for key 0; `f"{base} ({key:+d})"` otherwise, e.g. `Tush (+2)`, `Tush (-3)`.
- Stats, progress and summary use `song['name']` on both paths, whatever the folder.
- Tests reaching track-file code patch `packages.configuration.config.DOWNLOAD_FOLDER` (as `tests/unit/test_missing_track_files.py:24` does).
- Commands, from the worktree: tests `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q` (baseline 574 passed, 11 deselected); lint `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>` adds no findings over `main`; `ruff format` only new files.
- Doc edits land in the commit of the task that changes the behaviour they describe (doc-drift before each code commit).

## Review Focus

1. Key-0 song after a reload: only precount matters; an unreadable pitch is fine. Task 2.
2. `window.mixer` missing / not ready / JS raising: `read_mixer_state` returns `MixerState(None, None, True)`, never raises (except Chrome gone); the track fails with `MIXER_STATE_REASON`. Tasks 1, 2.
3. Tier 2 retry of song A after song B: the check reads A's URL and re-applies A's key. Task 2.
4. Existing tests: `make_automator()` and `tests/unit/test_automation_workflow.py` (own `setup_method`, plain `Mock` track manager, `:47`) get a default `read_mixer_state` of `MixerState("1", 0, True)`. Task 2.
5. A keyed browser download records stats under `song['name']`, not the folder. Task 4.

## Accepted limits (into `docs/known-issues.md` in the task named)

- The same URL at two keys in one run is unsupported: `_downloaded`, `_track_reasons` and Tier 1 key by URL, stats by name. Run them separately. (Task 4)
- A URL that never equals `driver.current_url` (redirect/normalisation, F19's suspected trigger; never seen: 0 `capture_session: navigating to` lines in the only log) makes every helper reload, so a keyed song or a page with default precount 0 fails each browser track loudly. The second-miss ERROR logs both URLs. (Task 2)
- A page without a `#precount` checkbox: the browser check skips precount; the direct path still sends `precount=1` (server behaviour for such a song unknown; none seen). (Task 2 writes the known-issues line, covering both paths)
- Retry tiers record their own reason ("browser retry failed"); the `_ensure_mixer_state` log line names the cause. (Task 2)
- Songs with `key != 0` download only via the browser (~slower) until a direct render at a non-zero key is verified. (Task 3)

---

### Task 1: `TrackManager.read_mixer_state`

**Files:**
- Modify: `packages/track_management/track_manager.py` (`MixerState` near the top; method right after `ensure_intro_count_enabled`)
- Test: `tests/unit/test_mixer_state.py` (new)

**Interfaces:**
- `MixerState = namedtuple("MixerState", "precount pitch has_precount_box")` in `track_manager.py`: `precount: str | None`, `pitch: int | None`, `has_precount_box: bool`.
- `TrackManager.read_mixer_state(self, song_url: str) -> MixerState`. Inside one `try`:
  - `self._navigate_to_song_if_needed(song_url)`;
  - poll with `WebDriverWait(self.driver, 10).until(lambda d: d.execute_script(MIXER_STATE_JS))` where `MIXER_STATE_JS` returns `null` until `window.mixer && window.mixer.parameters && window.mixer.tracks && window.mixer.tracks.length > 0` (the mixer is built, so the `#precount` caption is in the DOM; same condition `session_capture._read_mixer_tracks` waits on), then `{precount: parameters.precount !== undefined ? String(parameters.precount) : null, pitch: (typeof mixer.pitch === 'number') ? mixer.pitch : null, box: document.getElementById('precount') !== null}`;
  - pitch → `int` when a finite whole number (Selenium may return `2.0`), else `None`.
- Any exception, including `TimeoutException` → `MixerState(None, None, True)`, logged WARNING. `InvalidSessionIdException`/`NoSuchWindowException` re-raised (as `solo_track`).

- [ ] **Step 1: Write the failing tests** (`driver = Mock(current_url=URL)`, `URL = "https://example.com/song.html"`, `tm = TrackManager(driver, Mock())`, `patch("packages.track_management.track_manager.WebDriverWait")` with `.return_value.until.side_effect = lambda f: f(driver)`):
  - `test_reads_state`: script returns `{"precount": "1", "pitch": 2, "box": True}` → `MixerState("1", 2, True)`.
  - `test_float_pitch_becomes_int`: `2.0` → `2`; `1.5` → `None`.
  - `test_no_checkbox`: `box: False` → `has_precount_box is False`.
  - `test_mixer_never_ready_returns_unknown`: `until` raises `TimeoutException` → `MixerState(None, None, True)`.
  - `test_js_error_returns_unknown`: `execute_script` raises `JavascriptException` → same.
  - `test_chrome_gone_is_reraised`: raises `InvalidSessionIdException` → raises.
  - `test_navigates_when_on_another_page`: `current_url` = other URL → `driver.get.assert_called_once_with(URL)` and `names.index("get") < names.index("execute_script")` where `names = [c[0] for c in driver.method_calls]` (the patched wait also calls `find_element` in between).
  - `test_waits_until_mixer_built`: `until` calls the lambda; script returns `None` then a state → the state is returned (with `until.side_effect` that retries the lambda until truthy).
- [ ] **Step 2: Run** `.../bin/python -m pytest tests/unit/test_mixer_state.py -q` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: read live mixer key and intro count (fix 4)`.

### Task 2: re-apply mixer state before every browser download

**Files:**
- Modify: `karaoke_automator.py`: `MIXER_STATE_REASON = "key or intro count not set on the page"`; `_ensure_mixer_state`; calls in `_download_single_track` and `_attempt_track_download`.
- Modify: `tests/automator_helpers.py` (`make_automator`) and `tests/unit/test_automation_workflow.py` (`setup_method`, after `track_manager = Mock()`): `track_manager.read_mixer_state.return_value = MixerState("1", 0, True)`.
- Modify docs: `docs/known-issues.md` (limits marked Task 2; replace nothing yet); `docs/decisions.md` new entry "2026-12-20: fix 4 (mixer state after reload)" with item 1 "fail-closed browser check" (why: user choice; a wrong key/precount saved as success is the F9 failure).
- Test: `tests/unit/test_mixer_state.py`

**Interfaces:**
- `KaraokeVersionAutomator._ensure_mixer_state(self, song) -> bool`:
  - `key = song.get('key', 0)`; `ok(s) = (s.precount == "1" or not s.has_precount_box) and (s.pitch == key if key != 0 else s.pitch in (None, 0))`.
  - Read; INFO `🎛️ mixer state for '<name>': intro count=<precount>, key=<pitch>, box=<has_precount_box>` (every read).
  - Not ok → WARNING `🎛️ mixer state reset (intro count=<p>, key=<k>; want 1, <key:+d>) — reloading and setting it again`; `self.track_manager.verify_song_access(song['url'])` (fresh page: pitch 0, so `adjust_key` starts from 0; also handles a Fastly challenge); `self._setup_mixer_controls(song, key)`; read again (INFO line again); return its `ok`. Second miss → ERROR `❌ key or intro count still wrong for '<name>' (page URL <driver.current_url>, song URL <song['url']>)`.
  - Never accept a read that isn't a `MixerState`; tests must supply one.
- Wiring:
  - `_download_single_track`: after `record_track_start`, before `ensure_only_track_active`. On `False`: like the "Failed to solo track" branch (`karaoke_automator.py:703-709`) with `MIXER_STATE_REASON`: progress `'failed'`, `stats.record_track_completion(song['name'], track_name, success=False, error_message=MIXER_STATE_REASON)`, `_record_failed_download(song, track, MIXER_STATE_REASON)`; return `False`.
  - `_attempt_track_download`: after progress `'isolating'`, before `ensure_only_track_active`. On `False`: progress `'failed'` (if `self.progress`), return `False`.

- [ ] **Step 1: Write the failing tests** (`a = make_automator()`; `a._setup_mixer_controls = Mock()`; reads via `a.track_manager.read_mixer_state.side_effect = [MixerState(...), ...]`; `song2 = {"name": "Tush", "url": "https://example.com/tush", "key": 2}`, `song0` same with key 0; `BASS` from `tests.automator_helpers`; `DOWNLOAD_FOLDER` patched to `tmp_path`):
  - `test_matching_state_skips_setup`: song0, `("1", 0, True)` → `True`; setup and `verify_song_access` not called.
  - `test_reset_precount_is_reapplied`: song0, `[("0", 0, True), ("1", 0, True)]` → `True`; `verify_song_access(song0['url'])` then setup `(song0, 0)`, once each.
  - `test_reset_key_is_reapplied`: song2, `[("1", 0, True), ("1", 2, True)]` → `True`; setup `(song2, 2)`.
  - `test_still_wrong_after_setup_fails`: song2, `[("1", 0, True)] * 2` → `False`.
  - `test_key_zero_tolerates_unreadable_pitch`: song0, `("1", None, True)` → `True`, no setup.
  - `test_key_zero_stale_pitch_is_reset`: song0, `[("1", 2, True), ("1", 0, True)]` → `True`.
  - `test_no_checkbox_skips_precount`: song0, `(None, 0, False)` → `True`.
  - `test_unreadable_state_with_key_fails`: song2, `[(None, None, True)] * 2` → `False`.
  - `test_browser_download_not_attempted_on_mismatch`: `a._ensure_mixer_state = Mock(return_value=False)`; `_download_single_track(song0, BASS, 0)` → `False`; `download_current_mix` and `ensure_only_track_active` not called; `a.failed_downloads[0]['reason'] == MIXER_STATE_REASON`.
  - `test_retry_checks_state_for_its_own_song`: `_attempt_track_download(song2, BASS, 2)`, reads `[("1", 0, True)] * 2` → `read_mixer_state` called with `song2['url']`; `False`; `download_current_mix` not called.
- [ ] **Step 2: Run** the file → FAIL.
- [ ] **Step 3: Implement**; update both test setups; docs.
- [ ] **Step 4: Run** the whole unit suite → all PASS.
- [ ] **Step 5: Commit** `fix: re-apply key and intro count before browser downloads (F9)`.

### Task 3: direct path sends intro count itself; keyed songs use the browser

**Files:**
- Modify: `karaoke_automator.py`: `_download_all_tracks_direct_api` (next to `ctx.template_params['pitch'] = str(song_key)`, `:422`); `_download_all_tracks` (`:377-389`).
- Modify docs: `docs/site-flow/2026-05-09-mixer-state-capture.md` (`:94` "live precount is always "1" by the time we capture": now the orchestrator sends `precount=1` regardless; `_read_live_precount` only feeds the warning); `docs/decisions.md` same entry, item 2 "keyed songs browser-only until a direct render at key ≠ 0 is verified (why: no live evidence that basket.php renders `pitch` ≠ 0 or how it names the file; the browser path is the one with a state check)"; `docs/known-issues.md` (Task 3 limits).
- Test: `tests/unit/test_basket_timeout_fallback.py`

**Interfaces:**
- After capture: if `ctx.template_params.get('precount') != "1"`, WARNING `⚠️ page intro count was <value>; sending precount=1`; then always `ctx.template_params['precount'] = "1"`.
- `_download_all_tracks`: `if self.direct_api and song.get('key', 0) == 0:` direct path; else the browser loop. When `key != 0` and `self.direct_api`, INFO `🎵 key <key:+d>: browser downloads (direct-API not verified at a changed key)`.

- [ ] **Step 1: Write the tests** (reuse `_automator`/`_run`; give `_run` a `template_params` argument):
  - `test_precount_off_is_sent_as_on`: captured `"0"` → `DirectDownloader` built with `template_params["precount"] == "1"` (read `dl_cls.call_args`).
  - `test_precount_on_unchanged` (regression guard; passes before the change): `"1"` → `"1"`, no warning.
  - `test_keyed_song_uses_browser` (mock `a._download_all_tracks_direct_api`, patch `karaoke_automator.time.sleep`; `_run` returns `dl_cls` for the `call_args` checks): `_download_all_tracks({"name": "Tush", "url": "u", "key": 2}, TRACKS, 2)` with `direct_api=True` → `_download_all_tracks_direct_api` not called; `_download_single_track` called for each track.
- [ ] **Step 2: Run** → the two new behaviour tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the unit suite → PASS.
- [ ] **Step 5: Commit** `fix: direct-API always sends precount=1; keyed songs via browser (F19)`.

### Task 4: a non-zero key gets its own folder; stats keep the song name

**Files:**
- Modify: `karaoke_automator.py`: `_song_folder_name(self, song) -> str`; use it at the six sites; pass `song_name=song['name']` at both `download_current_mix` calls.
- Modify: `packages/download_management/download_manager.py`: `download_current_mix(..., track_index=None, song_name=None)`; `_setup_download_context` uses `song_name or song_folder` for stats; thread `song_name` (fallback `song_name or song_path.name` / `song_name or song_folder` when `None`, so callers that pass none are unchanged) through `_monitor_download_completion` → `start_completion_monitoring` (new `song_name=None` kwarg; thread `args`) → `_completion_monitor_worker` → `_initialize_monitoring_context` and `_handle_monitoring_error`, replacing `song_path.name` at `:461` and `:467`.
- Modify docs: `README.md:136` (key shown by the folder suffix, e.g. `Tush (+2)/`); `docs/known-issues.md:54-56` (replace "a changed `key` is fix 4's" with: a changed key downloads into its own folder; same-name songs still share one) plus the Task 4 limit; `docs/decisions.md` same entry, item 3 "folder suffix" (completes 2026-12-19 Phase 3 outcome item 2).
- Modify test: `tests/unit/test_automation_workflow.py:318` (expected `download_current_mix` call gains `song_name='Test Song'`).
- Test: `tests/unit/test_key_folders.py` (new)

**Interfaces:**
- `_song_folder_name(song)`: `base = song.get('name') or self.download_manager.extract_song_folder_name(song['url'])`; `key = song.get('key', 0)`; `base` if `key == 0` else `f"{base} ({key:+d})"`.

- [ ] **Step 1: Write the failing tests** (`make_automator()`; `DOWNLOAD_FOLDER` patched; `write_track` for usable MP3s):
  - `test_key_zero_folder_is_song_name`: `"Tush"`.
  - `test_key_suffix`: key 2 → `"Tush (+2)"`; key -3 → `"Tush (-3)"`.
  - `test_key0_track_does_not_count_for_key2_song`: `Tush/Bass.mp3` written → `_track_file_already_exists(song2, "Bass")` `False`; after `Tush (+2)/Bass.mp3` → `True`.
  - `test_browser_download_uses_key_folder_and_song_name`: song2, `read_mixer_state.return_value = MixerState("1", 2, True)`, `solo_track` True → `download_current_mix` kwargs `song_folder="Tush (+2)"`, `song_name="Tush"`.
  - `test_download_manager_stats_use_song_name`: real `DownloadManager` with `stats_reporter=Mock()` and `file_manager=MagicMock()` (`_initialize_monitoring_context` subscripts `_get_file_info`); also assert `start_completion_monitoring` hands `song_name` to the worker (patch `threading.Thread`, check its `kwargs`/`args`); call `_setup_download_context(url, "Bass", "Tush (+2)", 1, song_name="Tush")` → returns song name `"Tush"`; `_initialize_monitoring_context(Path("/x/Tush (+2)"), "Bass", song_name="Tush")["song_name"] == "Tush"`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**; docs.
- [ ] **Step 4: Run** unit suite and ruff on touched files → PASS.
- [ ] **Step 5: Commit** `feat: separate song folder per key; browser stats keep the song name (F12 key part)`.

### Task 5: sweep, gate 2, smoke, merge

- [ ] Doc-drift sweep (`doc-drift` skill) over the branch diff: `docs/architecture.md` (mixer setup, fallback chain: keyed songs browser-only), findings doc (F9, F19, F12 key part fixed in this PR), `CLAUDE.md` test count.
- [ ] Gate 2 per `docs/plans/2026-12-19-REVIEW_PLAN.md` § Review gates: one Fable reviewer on the branch diff; fix Critical/Important or reject with evidence; one re-review via `SendMessage`.
- [ ] Smoke per `docs/validation/smoke-test-recipe.md` (user OK 2026-12-20: any `songs.yaml` song at +2, scratch folder; run B is the same song at key 0, same OK class — confirm with the user before B). Song: ≤ 8 tracks, finished key-0 folder in `~/Dropbox/New_Song_Tracks/`. `SMOKE_DOWNLOAD_FOLDER` = new scratchpad folder per run.
  - **Run A (key +2, default mode; Task 3 routes it to the browser):** the scratch runner wraps `a._download_single_track` so that before the 2nd track it calls `a.driver.refresh()` (same URL: no helper navigates). PASS when:
    - folder `<name> (+2)` has N/N `.mp3`, no temp files 60 s after; success line; exit 0; the statistics report shows the song N/N;
    - every `mixer state` line has `box=True`;
    - first track's log: `mixer state for '<name>': intro count=1, key=2` (confirms `window.mixer.pitch`); if `key` isn't `2` while setup logged any key-adjust line, stop: Task 1's JS field is wrong;
    - 2nd track's log: `mixer state reset (… key=0 …)` then `intro count=1, key=2` (confirms reset-on-reload and re-apply);
    - key audible: ask the user to compare one pitched track (e.g. Bass) with the key-0 file; declined → NOT TESTED.
  - **Run B (key 0, default mode):** folder `<name>`; N/N; any `⚠️ page intro count was` warning reported; at least one `✅ direct-API:` line, else direct-API NOT TESTED (Fastly); browser-fallback tracks log `intro count=1, key=0`; `tools/audio_check.py match` against the key-0 folder PASS.
- [ ] Delete this plan; update the STATUS line of `docs/plans/2026-12-19-REVIEW_PLAN.md` and `HANDOFF.md`; PR; merge.
