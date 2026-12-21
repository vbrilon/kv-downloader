# Phase 4 step 2: browser path time limits — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline, as step 1 was) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One browser download try costs at most ~90 s when nothing arrives
(5 min only while a download visibly grows), and a song whose browser tracks
keep failing stops after 3 in a row.

**Architecture:** The click records a monotonic timestamp. The completion
monitor, already the gate that decides which file is this track's (step 1),
becomes the only wait after the dialog: it runs until a pure deadline
function says stop, and it watches only partial downloads new since the
click. The automator's browser loops share one helper that counts
consecutive failures.

**Tech Stack:** Python 3.14, Selenium, pytest with mocks and a fake clock.

**Spec:** `docs/decisions.md`, "2026-12-20: browser path time limits
(Phase 4 step 2)" (the user's four choices plus the executor's additions).
Background: item 7 of "2026-12-20: browser path file identity (Phase 4
step 1)"; `docs/known-issues.md`, "Legacy Selenium fallback timeouts
unbounded" and "First browser download click can get no dialog".

## Terms

- **Ledger, ruling, gate 2:** this plan runs under superpowers:executing-plans
  (inline). Its ledger is `.superpowers/sdd/<plan>/progress.md`; a
  "ruling" is a ledger line recording a deviation and why. Gate 2 is the
  whole-branch code review after Task 5 (review plan, "Review gates").
- **F33, F14…:** findings in `docs/investigations/2026-12-19-codebase-review-findings.md`.
  **M1–M3:** step 1's deferred minors, restated in Task 4.
- **Library copy:** the user's finished folder,
  `~/Dropbox/New_Song_Tracks/<song>/`, the audio reference.
- **"now"** is always `self._clock()`; all times are seconds on that clock.

## Global Constraints

- Values (the user's: 60, 30, 300, 3; the executor's, in the decision
  entry: the 30 s stall): file start limit **60 s** from the click;
  late-file wait **30 s** more; a growing partial extends the try up to
  **300 s** from the click; a partial that hasn't grown for **30 s** ends
  the try; stop a song after **3** consecutive failed browser tracks.
- Each failed try is recorded in stats exactly once. One accepted
  exception: if the monitor thread outlives its join timeout (Task 2), it
  could record again when it ends.
- No deletions of functions, modules, CLI flags or tools (step 3 does those
  with evidence and the user's OK). `FileManager.wait_for_download_to_start`
  stays in the file; only its call from the browser path goes.
  `DOWNLOAD_MAX_WAIT`, replaced by this step's constants, is removed in
  Task 2 (a constant this change replaces, not a feature; its only user
  is `download_manager.py`).
- No live run beyond the smoke run in "Smoke run", which needs the user's
  OK naming the song.
- Tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`,
  output redirected to a file. Lint: `bin/ruff check <files>`, no new
  findings against `main` (compare with `git show main:<file>` written to
  the scratchpad and checked the same way).
- Log lines carry no secrets, cookies or account details.

## Review Focus

1. Chrome's partial names change during a download (`Unconfirmed N.crdownload`
   → `<name>.mp3.crdownload` → `<name>.mp3`): a rename to a new partial name
   counts as growth, not as a stall.
2. A `.crdownload` already in the folder before the click, under its
   pre-click name, never counts as growth, so it can't stretch a try to
   5 min. (Renamed after the click, it is a new name: accepted, see Known
   limits.)
3. A file arriving 60–90 s after the click that names this track is saved
   as the track (and logged as late); a file naming another track in that
   window does not end the wait.
4. The browser stop-after-3 count: a track skipped because it is already on
   disk resets it; a run-stopper (Chrome gone, unsolved CAPTCHA) still
   propagates; a song switched from the direct path to the browser mid-way
   starts its browser count at 0.
5. A try that ends by the deadline records "No download file" or "Download
   incomplete" once, and never also "Monitoring error".

## Known limits (accepted; Task 5 records them in known-issues)

- **Any new partial counts as growth**, including one that isn't this
  click's: a previous try's late partial, a leftover renamed after the
  click, or a finished track that reverts to `.crdownload`
  (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`).
  Each first sighting extends the try by at most 30 s and makes its reason
  "Download incomplete"; only continued growth reaches 5 min.
- **The late-file wait narrows the render-shift gap, it doesn't close it**:
  a render later than 90 s, a try ended by an unidentified file, or a
  "Monitoring error" still lets the next click overlap a pending render.
- **"Retries nothing" has one exception:** a stopped song's track that
  had downloaded but whose `.mp3` vanished afterwards (the rename-revert
  case) is still queued once by `_queue_missing_track_files`
  (`karaoke_automator.py:914-925`); it recovers a track that did download.
- **A monitor thread that outlives its join** (unreachable while its own
  deadline holds) is non-daemon: it keeps the driver in use and delays
  process exit, and may record a second failure.

---

### Task 1: The deadline rule and its constants

**Files:**
- Modify: `packages/configuration/config.py:49` (add constants beside `DOWNLOAD_MAX_WAIT`)
- Modify: `packages/download_management/download_manager.py` (module level, near `classify_download`)
- Test: `tests/unit/test_browser_time_limits.py` (new)

**Interfaces:**
- Produces, in `config.py`: `BROWSER_FILE_START_LIMIT = 60`,
  `BROWSER_LATE_FILE_WAIT = 30`, `BROWSER_STALL_LIMIT = 30`,
  `BROWSER_TRANSFER_LIMIT = 300`, `BROWSER_CASCADE_ABORT_AFTER = 3`.
- Produces, in `download_manager.py`:
  `browser_try_deadline(click_at: float, last_growth_at: float | None) -> float`
  — the monotonic time after which the try gives up.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_browser_time_limits.py`:

```python
from packages.download_management.download_manager import browser_try_deadline

def test_no_partial_gives_up_90s_after_click():
    assert browser_try_deadline(1000.0, None) == 1090.0

def test_growth_extends_to_stall_limit():
    assert browser_try_deadline(1000.0, 1080.0) == 1110.0   # 80 s + 30 s stall

def test_early_growth_never_shortens_the_base_wait():
    assert browser_try_deadline(1000.0, 1005.0) == 1090.0

def test_growth_capped_at_transfer_limit():
    assert browser_try_deadline(1000.0, 1290.0) == 1300.0
```

- [ ] **Step 2: Run them**: `… -m pytest tests/unit/test_browser_time_limits.py -q`.
  Expected: ImportError (`browser_try_deadline` not defined).

- [ ] **Step 3: Implement.** Rule: `base = click_at + START + LATE`; with no
  growth return `base`; else `min(click_at + TRANSFER, max(base, last_growth_at + STALL))`.
  Import the constants from `..configuration.config` beside the names it
  imports already.

- [ ] **Step 4: Run them, then the suite.** Expected: 4 passed; suite green.

- [ ] **Step 5: Commit** `feat: browser try deadline rule and constants`.

### Task 2: The monitor runs to the deadline; start detection is its own

**Files:**
- Modify: `packages/download_management/download_manager.py`:
  `_execute_download_click` (`:226-286`), `_execute_download_action`
  (`:413-430`), `download_current_mix` (`:287-345`),
  `_monitor_download_completion` (`:432-477`), `start_completion_monitoring`,
  `_completion_monitor_worker`, `_initialize_monitoring_context`,
  `_monitor_download_progress` (`:650-706`), `_check_for_in_progress_downloads`,
  `_check_for_new_downloads` (`:730`; it reads `context['waited']` at
  `:738`, `:767`), `_get_initial_file_snapshot`,
  `_update_progress_if_needed` (`:883-886`), `_handle_timeout`.
- Modify tests:
  - Thread stubs return a bare `Mock()`, whose `is_alive()` is truthy, so
    the new join check would fail them: `tests/unit/test_unit_comprehensive.py:293-296`
    and `:362-364` (and drop their `wait_for_download_to_start` stubs),
    `tests/unit/test_browser_file_identity.py:243-245` and `:337`. Each
    stub sets `is_alive.return_value = False`.
  - `tests/unit/test_completion_debug.py`: all four tests build
    `Mock(spec=DownloadManager)`, which has no `_clock` (an instance
    attribute): each sets `dm._clock = FakeClock()` and
    `dm._wait_for_check_interval = lambda s: dm._clock.advance(s)`, so the
    two that end by timeout don't spin 90 real seconds. `:77`'s
    `_handle_timeout` assertion gains the reason (`"No download file"`);
    `:29`'s `lambda p:` follows the new `_check_for_in_progress_downloads`
    signature. Their hand-made context dicts (`:36-38`, `:70-72`,
    `:97-99`, `:121-123`) are built with `_initialize_monitoring_context`
    instead, so they carry the new keys; their
    `_check_for_in_progress_downloads` mocks (`:63`, `:90`, `:114`) return
    `{}` (the new dict contract), not `[]`.
  - Any other test the suite shows using `context['waited']`/`['max_wait']`.
- Test: `tests/unit/test_browser_time_limits.py`

**Interfaces:**
- Consumes: Task 1's constants and `browser_try_deadline`.
- Produces:
  - `DownloadManager._clock` — an attribute set in `__init__` to
    `time.monotonic`; tests replace it.
  - `_execute_download_click(button) -> float` and
    `_execute_download_action(button, track_index) -> float`: the clock
    reading taken right after the JS click succeeds.
  - Keyword `click_at: float | None` threaded like `initial_files`
    (`_monitor_download_completion` → `start_completion_monitoring` →
    worker → `_initialize_monitoring_context`); `None` means "now".
  - Context keys: `click_at`, `last_growth_at` (None), `partials`
    (dict name → size, replaced each check), `late_logged` (bool).
    `waited`/`max_wait` go. Growth = a partial name not in the previous
    check's `partials` (its first sighting included) or a larger size for
    the same name; a vanished or smaller partial is not growth.
  - `_check_for_in_progress_downloads(song_path, initial_files) -> dict[str, int]`:
    `.crdownload` files not in `initial_files`, name → size.
  - `_get_initial_file_snapshot` also includes `.crdownload` names.
  - `_handle_timeout(track_name, track_index, song_name, reason)`.
    Reasons, exact: `"No download file"` (`last_growth_at` never set),
    `"Download incomplete"` (it was: stalled 30 s, or the 300 s cap).
  - `DOWNLOAD_MAX_WAIT` leaves `config.py` and the import.

Test helpers (in `tests/unit/test_browser_time_limits.py`, imported by
the other test files that need them): a `FakeClock` with `__call__`,
`advance(s)`, `at(t, fn)` (run `fn()` once when the clock first reaches
`t` seconds after its start) and `every(fn, until=None)` (run `fn()` on
each `advance` until `t` = `until`); `advance` runs due callbacks. This is
how tests put files in the folder and grow partials at given times. A
local `make_dm()` builds a real `DownloadManager` (as
`test_browser_file_identity.make_dm` does) **without** its
`_handle_timeout` stub, so stats records happen; `dm._clock = clock`; `dm._wait_for_check_interval =
lambda s: clock.advance(s)`; `dm._wait_for_download_readiness = Mock(return_value=True)`;
`dm._check_and_handle_inline_popups = Mock()`; files written with `write_mp3(path)` / `raw(label, key="", dup="")` from
`tests/unit/test_browser_file_identity.py` (import them). Folder at
`tmp_path`; `initial_files` holds bare file names. Stats assertions read
`dm.stats_reporter.record_track_completion.call_args_list` and its
`error_message` keyword; `result` is the dict `{"success": False}`; the
`1` passed to `_monitor_download_progress` is the track index.

- [ ] **Step 1: Write the failing tests** (each builds a context with
  `_initialize_monitoring_context(tmp_path, "Bass", song_name="Song",
  initial_files=set(), gate={'names': ["Bass", "Drum Kit"], 'expected_key': 0},
  click_at=clock())` and runs `_monitor_download_progress(ctx, 1, result)`):
  - `test_no_file_gives_up_at_90s`: nothing written. Assert
    `result["success"] is False`, `clock() - start` is between 90 and 92,
    stats recorded once with `error_message="No download file"`.
  - `test_late_matching_file_is_kept`: a side effect on the clock writes
    `raw("Bass")` once 75 s have passed. Assert success, `Bass.mp3` exists,
    and a log line containing `"Late file for Bass"` (caplog).
  - `test_other_track_in_late_window_does_not_end_wait`: `raw("Drum Kit")`
    at 70 s, nothing else. Assert failure at ~90 s with `"No download file"`,
    `Drum Kit`'s raw file still present.
  - `test_growing_partial_extends_past_90s`: a new `x.mp3.crdownload` whose
    size grows by 1 KB each check until 150 s, then `raw("Bass")` appears
    and the partial is removed. Assert success and no `"Late file"` line
    (the late wait never began: growth was seen before 60 s).
  - `test_stalled_partial_ends_try`: a new partial written at 20 s that
    never grows. Assert failure at ~90 s (base wait) with
    `"Download incomplete"`; then the same with growth until 100 s and no
    growth after: failure at ~130 s.
  - `test_partial_capped_at_300s`: growth every check forever. Assert
    failure at ~300 s, `"Download incomplete"`.
  ("~" = within two check intervals: ≤ 4 s after the stated time.)
  - `test_file_in_last_interval_is_found`: `raw("Bass")` written at
    89.5 s (`at(89.5, …)`, firing during the 89→90 advance, after the
    last in-loop check). Assert success (the loop
    scans once more after the deadline).
  - `test_early_file_not_called_late`: the readiness wait (mocked) advances
    the clock to 60 s and `raw("Bass")` was written at 20 s. Assert success
    and no `"No file for Bass 60 s"` line (classify before the late
    warning).
  - `test_leftover_partial_is_not_growth`: a partial present in
    `initial_files` that grows. Assert failure at ~90 s, `"No download file"`.
  - `test_renamed_partial_counts_as_growth`: `Unconfirmed 1.crdownload` at
    10 s, renamed to `x.mp3.crdownload` at 85 s, growing to 140 s, then
    `raw("Bass")`. Assert success.
  - Every test that reaches the loop uses the FakeClock; Step 4 checks
    that the suite's wall time stays near today's ~28 s.
  - `test_browser_path_skips_start_detection` (through
    `download_current_mix` with `_execute_download_action` mocked to return
    `clock()`, the monitor stubbed with a thread whose
    `is_alive.return_value = False`): assert
    `file_manager.wait_for_download_to_start` was not called and the
    monitor received `click_at`.
  - `test_monitor_join_is_bounded`: `start_completion_monitoring` returns a
    thread Mock; assert `join` was called with
    `timeout=BROWSER_TRANSFER_LIMIT + 30`, and that a thread still alive
    afterwards gives `False`, an ERROR log, and exactly one stats record,
    made by the caller, `error_message="Monitoring did not finish"`.

- [ ] **Step 2: Run them.** Expected: failures (unknown `click_at`, old
  timing).

- [ ] **Step 3: Implement.**
  - Click: return `self._clock()` right after `js_click_with_scroll`
    succeeds, before the 30 s dialog wait, which stays (it sits inside the
    60 s). When the dialog never opens the click still returns its time
    and the monitor runs as usual.
  - `_monitor_download_completion`: no `wait_for_download_to_start`, no
    "Download not detected" branch; start the monitor with `click_at`;
    `join(timeout=BROWSER_TRANSFER_LIMIT + 30)`; if the thread is alive
    after it, log ERROR `"❌ Monitoring for {track} did not finish"`, record
    the failure once (`"Monitoring did not finish"`, progress 'failed') and
    return False. The worker's own deadline makes this unreachable in
    practice; if it ever finished later it could record a second time
    (accepted: a ruling, not engineered around).
  - `_monitor_download_progress`: readiness wait gets
    `max_wait=max(0, click_at + BROWSER_FILE_START_LIMIT - now)`. Loop while
    `self._clock() < browser_try_deadline(click_at, last_growth_at)`: read
    new partials; a new name or a larger size sets `last_growth_at = now`;
    classify finished files exactly as now (accepted → handle and return;
    unidentified → fail at once with today's `"Unidentified download file"`,
    no late wait: the render landed; other → keep waiting). Once past
    `click_at + BROWSER_FILE_START_LIMIT` with no growth ever, log once at
    WARNING: `"⏳ No file for {track} 60 s after the click; waiting up to
    30 s more for a late file before the next click"` and set
    `late_logged`. A file accepted while `late_logged` is set logs INFO
    `"✅ Late file for {track}, {N} s after the click"` (N whole seconds).
    Keep the adaptive 1 s / 2 s check interval as it is. Partials are read
    only in the loop, after the readiness wait returns; that wait ends by
    60 s after the click at the latest. Each pass classifies files first,
    then decides on the late warning. After the loop ends by deadline, scan
    once more before recording the failure. The accepted-file INFO line
    adds the file's age, `written {int(time.time() - st_mtime)} s ago`, so
    the log shows when it arrived.
  - `waited`/`max_wait` readers: messages use `elapsed = int(now -
    click_at)`; the `% 5`, `% LOG_INTERVAL_SECONDS` and
    `% PROGRESS_UPDATE_LOG_INTERVAL` throttles (`:697`, `:767`, `:883`)
    become "when `elapsed` reaches the context's `next_…` key, log and
    advance it by the same interval" (one key per throttle:
    `next_progress_log`, `next_idle_log`, `next_progress_update`). The 3 s
    wait after a failed readiness wait (`:666-667`) is dropped: the loop
    checks every 1–2 s anyway.
  - On exit by deadline: `_handle_timeout(..., reason)` with the reason by
    whether `last_growth_at` was ever set.
  - `_update_progress_if_needed`: progress from elapsed /
    (`BROWSER_FILE_START_LIMIT + BROWSER_LATE_FILE_WAIT`), same 25–95 % range.

- [ ] **Step 4: Run the new file, then the suite.** Expected: all pass. Fix
  each existing test the suite flags by moving it to the new contract
  (ledger a ruling per file).

- [ ] **Step 5: Commit** `fix: one deadline per browser try; start detection from the monitor (F33)`.

### Task 3: Stop a song after 3 failed browser tracks in a row

**Files:**
- Modify: `karaoke_automator.py`: `_download_all_tracks` (`:440-458`),
  `_download_all_tracks_direct_api` (`:460-592`, the `CaptureError` loop and
  the in-loop switches to the browser), `_record_skip_due_to_cascade_abort`
  (`:631-644`), `_download_track_direct_api_clearing_challenge` (`:594-629`).
- Modify test: `tests/unit/test_bot_challenge.py::test_second_challenge_switches_run_to_browser_downloads`
  (`:184-195`): `_download_single_track` is no longer called inside the
  clearing function; assert it isn't, and that `direct_api` is False.
  `test_rest_of_song_uses_browser_after_switch` (`:208-227`) keeps its
  assertions (all three tracks through the browser).
- Test: `tests/unit/test_browser_cascade.py` (new)

**Interfaces:**
- Consumes: `BROWSER_CASCADE_ABORT_AFTER` (Task 1).
- Produces:
  - `_download_tracks_browser(self, song, tracks, song_key) -> None`
    (`song` the config dict, `song_key` passed through): calls
    `_download_single_track(song, track, song_key)` for each track with
    `time.sleep(BETWEEN_TRACKS_PAUSE)` after each attempted track, as the
    loops do today; after `BROWSER_CASCADE_ABORT_AFTER` consecutive `False`
    results, logs ERROR `f"❌ {N} browser downloads in a row failed for
    '{song['name']}': skipping its remaining tracks"` (N from the constant)
    and skips the rest, without pauses, through
    `_record_skip_due_to_cascade_abort(song, track, reason=...)`. It also
    removes this song's entries from `failed_downloads`, matched by
    identity (`f['song'] is song`: the same URL at another key is another
    song), their reasons staying in `_track_reasons`, so a stopped song is retried nowhere, as on the
    direct path (the user's choice, 2026-12-20). A `True`
    (including skip-existing) resets the count. Exceptions propagate.
  - `_record_skip_due_to_cascade_abort(self, song, track, reason="skipped after consecutive direct-API failures")`;
    the browser reason is `f"skipped after {N} browser failures in a row"`.
  - The retry tiers keep calling `_attempt_track_download` directly; the
    stop-after-3 applies to a song's first pass only.
  - All three browser loops call the helper. In the direct loop, the first
    time a track must go to the browser (`song_on_browser`, a run-wide
    switch, or the `BasketTimeoutError`/`DirectAPIRequestError` branch),
    hand it the tracks from that one on and leave the loop: for the
    `BasketTimeoutError`/`DirectAPIRequestError` branch that includes the
    track that raised (as today). The run-wide switch: the clearing
    function (`:626-629`) stops downloading the track itself; it sets
    `self.direct_api = False` and returns None, and the loop's existing
    `if not self.direct_api` check after the call hands the helper the
    tracks from this one on. So every browser try of a song is counted. The
    direct path's own failure count doesn't carry over. The
    `label_unverified` coverage warning after the loop still runs.

- [ ] **Step 1: Write the failing tests** (automator built as in
  `tests/unit/test_automation_workflow.py`; `_download_single_track` mocked
  with a list of return values; `time.sleep` patched):
  - `test_three_failures_skip_the_rest`: results `[False, False, False]`
    for 5 tracks → called 3 times; the other 2 go to
    `_record_skip_due_to_cascade_abort` with the browser reason.
  - `test_success_resets_count`: `[False, False, True, False, False, True]`
    for 6 tracks → all 6 tried.
  - `test_run_stopper_propagates`: the 2nd call raises
    `BotChallengeError` → it propagates, no skip recorded.
  - `test_keyed_song_uses_helper` and `test_capture_failure_uses_helper`:
    `_download_all_tracks` with `key: 2`, and with `capture_session` raising
    `CaptureError`, each call `_download_tracks_browser` with all tracks.
  - `test_basket_timeout_hands_rest_to_helper`: the 2nd of 4 direct tracks
    raises `BasketTimeoutError` → helper gets tracks 2–4, the direct
    downloader is not called again.
  - `test_stopped_song_is_not_retried`: `_download_single_track` mocked
    to append a `failed_downloads` entry for its track and return False;
    after the stop, `failed_downloads` has no entry for this song (an entry
    for the same URL at another key stays), and `_track_reasons` holds the browser skip
    reason for the 2 skipped tracks.
  - `test_run_wide_switch_counts_the_switching_track`: the 1st direct
    track raises `BotChallengeError` twice (run-wide switch), browser
    results `[False, False, False]` for 4 tracks → 3 browser calls,
    starting with track 1, and 1 skip.

- [ ] **Step 2: Run them.** Expected: AttributeError
  (`_download_tracks_browser`).

- [ ] **Step 3: Implement** per the Interfaces block.

- [ ] **Step 4: Run the new file and the suite.** Expected: all pass.

- [ ] **Step 5: Commit** `fix: stop a song after 3 failed browser tracks in a row`.

### Task 4: No-dialog evidence, and step 1's three minors

**Files:**
- Modify: `packages/download_management/download_manager.py`:
  `_execute_download_click` (the `TimeoutException` branch),
  `classify_download` (`:54`, its warning at `:83`),
  `_initialize_monitoring_context`, `_check_for_new_downloads` (`:730`),
  `_find_new_completed_files` (`:909`, its log at `:923`),
  `_handle_completed_download` (`:789`, the "not renamed" branch).
- Modify test: `tests/unit/test_browser_file_identity.py::test_fallback_without_names_is_exact_only`
  (`:95-99`): keep the classification assertion, drop the caplog one
  (the warning moves; `test_no_list_warning_once` covers it).
- Test: `tests/unit/test_browser_time_limits.py`

**Interfaces:**
- Produces: `_log_no_dialog_state(self) -> None`: one
  `driver.execute_script` returning a dict, logged at WARNING as
  `"🔎 No-dialog page state: {dict}"`; any exception logs at DEBUG and
  returns. Keys, exact: `readyState` (`document.readyState`), `mixer`
  (`typeof window.mixer`), `getMix` (`typeof (window.mixer && mixer.getMix)`),
  `msSinceLoad` (`Math.round(performance.now())`), `path`
  (`location.pathname`), `openOverlays` (count of
  `DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR`), `modalText` (first 200 chars of
  the text of `DOWNLOAD_MODAL_CONTENT_SELECTOR`, whitespace collapsed).
  Both selectors from `..configuration.selectors`. No cookies, no
  query string.

- [ ] **Step 1: Write the failing tests** (click tests use
  `driver.find_elements.return_value = []`, so the stale-dialog check
  from step 1 passes):
  - `test_no_dialog_logs_page_state`: `WebDriverWait(...).until` raises
    `TimeoutException`, `execute_script` returns a dict → one WARNING
    containing `"No-dialog page state"` and `"readyState"`.
  - `test_no_dialog_probe_error_is_harmless`: `execute_script` raises →
    the click still returns a float.
  - `test_stray_logged_once` (M1): a `raw("Drum Kit")` file present for 10
    checks while monitoring "Bass" → exactly one `"Found NEW completed
    download"` record for it.
  - `test_no_list_warning_once` (M2): monitoring with `names=[]` over 5
    checks with one non-matching file → exactly one `"no song track list"`
    record; `classify_download` itself logs nothing.
  - `test_not_renamed_says_target_exists` (M3): `Bass.mp3` already exists
    and the rename returns the input path → the ERROR contains
    `"Bass.mp3 already exists"`.

- [ ] **Step 2: Run them.** Expected: 5 failures.

- [ ] **Step 3: Implement.** M1: `_find_new_completed_files` stops logging;
  `_check_for_new_downloads` logs `"✅ Found NEW completed download: …"`
  once per name (a context set `seen`), and its per-check "🔍 Checking…"
  line goes to DEBUG. M2: the warning, text unchanged (`"⚠️ gate has no
  song track list for '{track}': exact name match only"`), moves to
  `_initialize_monitoring_context`, once, when `gate['names']` is empty or
  doesn't contain the track (both cases where `classify_download` falls
  back to an exact match). `seen` joins the context keys beside `warned`.
  M3: when `<song folder>/<track>.mp3` exists, the "not renamed" ERROR
  ends `" ({track}.mp3 already exists)"`.

- [ ] **Step 4: Run the file and the suite.** Expected: all pass.

- [ ] **Step 5: Commit** `fix: log page state when no dialog opens; step 1 minors`.

### Task 5: Docs

- [ ] `docs/known-issues.md`:
  - Keep the heading "Legacy Selenium fallback timeouts unbounded" (five
    live links cite it, two in decision entries) and rewrite its body as
    what remains. The limits themselves are cited, not restated: the
    decision entry and the `BROWSER_*` names in `config.py`. Keep only the
    derived worst case for an all-failing 11-track song with no partials:
    3 tries × ~90 s, 8 skipped, no retries ≈ 4.5 min plus solo and pause
    time. Add this plan's Known limits. Keep its "Also legacy-only
    (fix 6)" paragraph, minus the `wait_for_download_to_start` sentence
    (no longer on this path).
  - `:75-76` ("exit can lag up to `DOWNLOAD_MAX_WAIT` (90 s)"): the lag
    is now up to `BROWSER_TRANSFER_LIMIT` (300 s) while a partial grows,
    ~90 s otherwise.
  - "Browser file-identity limits": the render-shift bullet says the
    late-file wait narrows the gap after a timeout (Known limits above);
    strays no longer trip start detection (F33).
  - "First browser download click can get no dialog": the page state is
    now logged (`No-dialog page state`); next step is reading it.
- [ ] `docs/architecture.md`: the "Cross-mode (headless vs visible)…30 s
  server-generation buffer" paragraph → one sentence pointing to the
  decision entry; `:38`'s `DOWNLOAD_MAX_WAIT` example → `BROWSER_FILE_START_LIMIT`.
- [ ] `docs/investigations/2026-12-19-codebase-review-findings.md`: mark
  F33 fixed (Phase 4 step 2); in "Feed for Phase 4", the
  `wait_for_download_to_start` line now says no production caller is left
  (only `packages/di/` and tests): a step 3 candidate.
- [ ] `docs/decisions.md`: no new entry (the step 2 entry, with the
  user's no-retry ruling, is on this branch); add any ruling that changes
  a value.
- [ ] `CLAUDE.md`: test count.
- [ ] Doc-drift check over the claims this branch touched
  (`doc-drift` skill).
- [ ] Commit `docs: Phase 4 step 2 (browser time limits)`.

## Smoke run

One run, after gate 2, on the user's OK naming the song: a `songs.yaml`
song, browser-only (`SMOKE_BROWSER_ONLY=1`), key 0, scratch folder (recipe:
`docs/validation/smoke-test-recipe.md`). Pass: every track downloaded;
`tools/audio_check.py match` PASS against the library copy; per-track
click-to-file times within the 2026-12-20 range (≤ ~40 s; median
10–25 s); no try exceeds 90 s without a growing partial; no failed try
other than at most one first-click miss. If a no-dialog miss happens, the
`No-dialog page state` line goes into the known-issues section. Record in
`docs/validation/2026-12-20-phase4-step2-smoke.md`, linked from the
known-issues time-limits section in the same commit (`docs/validation/`
has no index; the CLAUDE.md row points at the folder).

## Finish

PR, merge (global flow), delete this plan, update the review plan's STATUS
(step 2 merged; next step 3) and `HANDOFF.md`.
