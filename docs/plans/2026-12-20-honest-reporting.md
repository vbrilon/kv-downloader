# Honest end-of-run reporting: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a run names every track not on disk and every song it couldn't
process, prints "All tracks downloaded successfully!" only when that is
true, keeps going after one song's error (except the two run-stoppers
below), and exits non-zero when anything is missing.

**Architecture:** the summary's truth is the song folder: at the end of the
run every expected track is checked for `<sanitized name>.mp3`. Failure
paths only record a reason string for the summary. Song-level failures go
in their own list. `failed_downloads` stays what it is today: the retry
queue, nothing more. Stats keep one entry per track and per song.

**Tech Stack:** Python 3.14, pytest, `unittest.mock`; Selenium exceptions
from `selenium.common.exceptions`.

**Spec:** [`2026-12-20-honest-reporting-design.md`](2026-12-20-honest-reporting-design.md)
(read it first). Findings: F1–F4, F13, F24, F25 in
`docs/investigations/2026-12-19-codebase-review-findings.md`.

## Global Constraints

- Work in the worktree `/Users/victorbrilon/Code/kv-downloader-honest`
  (branch `feature/honest-reporting`). It has no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python` and `.../bin/ruff`
  from inside it.
- Tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  run from inside the worktree (`python -m` puts the worktree first on
  `sys.path`, so the worktree's code is tested; the project is not
  installed into the venv), under
  `(ulimit -u $(( $(ps -A -o user= | grep -c "^$USER") + 300 )); timeout 300 …)`,
  output redirected to a file, never piped into `tail`/`head`. Baseline:
  475 passed.
- Background, if needed: review plan `docs/plans/2026-12-19-REVIEW_PLAN.md`
  § Glossary (Tier 1/2, cascade abort, 503 switch) and § Review gates.
- The executor pushes, opens one PR and merges per the review plan's
  Merging rule; implementers only commit.
- No change to how a track downloads, which path it takes, when the
  cascade abort fires, the 503 switch, or the Tier 1/Tier 2 retry targets. Direct-API
  failures stay un-retried via the browser.
- **Run-stoppers** (user decisions 2026-12-20): Chrome gone
  (`InvalidSessionIdException`, `NoSuchWindowException`) and an unsolved
  Fastly CAPTCHA (`BotChallengeError`, `packages/utils/bot_challenge.py`)
  stop the run; any other exception in a song is recorded and the run
  moves on.
- Success line text stays exactly `✅ All tracks downloaded successfully!`.
- Exit codes: 0 clean, 1 anything missing or failed, 130 on SIGINT/SIGTERM
  (whatever the summary says).
- Write code with Write/Edit only; no extracting code from this plan with
  shell tools. Never run anything live; the smoke run is the executor's,
  after the user's OK.
- Format only lines you touch (no repo-wide `ruff format`, decision
  2026-12-19 #2); `ruff check` on touched files adds no new errors.

## Review Focus

1. **A song raises after some tracks downloaded:** its finished tracks are
   not listed; its unfinished ones are, plus a song-failure line. (Task 3)
2. **Chrome dies, or a CAPTCHA goes unsolved, mid-run:** the run stops,
   Tier 2 is skipped, the current song is a song failure, later songs are
   "not attempted", exit 1. (Task 3)
3. **A reverted rename:** a track counted as downloaded whose `.mp3` is gone
   at the end is listed with reason "no .mp3 at end of run" and counted
   failed in the stats. (Task 2)
4. **`--max-tracks N`:** tracks beyond N are never expected, never listed.
   (Task 2)
5. **Ctrl-C during a download, then a second Ctrl-C during cleanup:** the
   summary for what was reached prints once, Chrome still quits, exit 130.
   (Task 5)

---

### Task 1: Stats keep one entry per track, and song failures

**Files:**
- Modify: `packages/progress/stats_reporter.py`
- Test: `tests/unit/test_stats_reporter.py`

**Interfaces:**
- Produces: `StatsReporter.mark_track_failed(song_name: str, track_name: str, track_index: int, error_message: str) -> None`;
  `StatsReporter.mark_song_failed(song_name: str, song_url: str, reason: str) -> None`;
  `record_track_start` and `record_track_completion` keep their signatures.

Today a track entry is a dict in the list `song_data['tracks']`, found by
name (`_get_track_data`); counters are `song_data['completed_tracks'|'failed_tracks'|'total_download_time']`
and `total_tracks_completed|failed`, `total_download_time`; failed
completions also append to `errors_encountered`.

- [ ] **Step 1: Write failing tests** (in `TestStatsReporter`):
  - `test_restart_of_same_track_is_not_a_new_attempt`: start song (1
    track); `record_track_start` twice for "Bass"; complete success →
    `total_tracks_attempted == 1`, `total_tracks_completed == 1`,
    `len(song['tracks']) == 1`.
  - `test_failed_then_succeeded_track_counts_as_completed_only`: start,
    complete failure ("503"), start, complete success → completed 1,
    failed 0; song `completed_tracks == 1`, `failed_tracks == 0`;
    `errors_encountered == []`; after `finish_song`, status `'completed'`.
  - `test_completed_twice_counts_once`: start, success, success →
    completed 1.
  - `test_mark_track_failed_overrides_completed`: start, success, then
    `mark_track_failed(..., "no .mp3 at end of run")` → completed 0,
    failed 1, track status `'failed'`, error message stored.
  - `test_mark_track_failed_keeps_timing_and_one_error`: start (patch
    `time.time` to 0), failure at t=12, then `mark_track_failed` at t=3600 →
    `total_download_time == 12`, `len(errors_encountered) == 1` with the
    new message.
  - `test_mark_track_failed_without_start_creates_entry`: no
    `record_track_start`; `mark_track_failed` → attempted 1, failed 1.
  - `test_song_with_zero_tracks_is_failed`: `start_song(..., 0)`,
    `finish_song` → status `'failed'`.
  - `test_mark_song_failed_on_unknown_song_creates_failed_entry`:
    `mark_song_failed("X", "u", "re-login failed")` → one song entry, status
    `'failed'`, `song_failure == "re-login failed"`.
  - `test_mark_song_failed_with_a_completed_track_is_partial`: started song,
    one track completed, then `mark_song_failed` → status `'partial'`.
  - `test_report_recomputes_status_after_late_result`: finish song with one
    failed track, then start+success that track (Tier 2) →
    `generate_final_report()` contains `Fully Completed: 1`.
- [ ] **Step 2: Run them; expect FAIL** (counts 2, status `partial`, no
  `mark_track_failed`/`mark_song_failed`).
- [ ] **Step 3: Implement.**
  - Private `_clear_outcome(song_data, track_data)`: when the entry's
    status is `'completed'` or `'failed'`, undo its counter (song and
    total), subtract its `download_time` from the song and total, and
    remove that track's entries (same song and track name) from
    `errors_encountered`.
  - `record_track_start`: on an existing entry, `_clear_outcome`, then
    reset `start_time`, status `'in_progress'`; increment
    `total_tracks_attempted` only for a new entry.
  - `record_track_completion`: `_clear_outcome` first (covers two
    completions with no start between), then today's behaviour.
  - `mark_track_failed`: create the entry if missing (counts as attempted;
    `track_index` stored on a new entry only); `_clear_outcome`; set status
    `'failed'` and `error_message`, count it failed, append one
    `errors_encountered` entry. Timing is unchanged: the entry's
    `start_time`/`end_time`/`download_time` stay, and its `download_time`
    stays counted in the song and total (add back what `_clear_outcome`
    subtracted). A song never started in stats: no-op.
  - `mark_song_failed`: find the song by name (most recent), or append a
    new entry (`track_count` 0, url given); set
    `song_data['song_failure'] = reason` and
    `song_data['status'] = self._song_status(song_data)`.
  - One helper `_song_status(song_data) -> str`: `'failed'` if nothing
    completed (incl. `track_count == 0`); else `'partial'` if any track
    failed or `song_failure` is set; else `'completed'`. Used by
    `finish_song`, `generate_final_report` and `save_detailed_report`
    (recomputed there, so late results count).
- [ ] **Step 4: Run `tests/unit/test_stats_reporter.py`; expect PASS**, old
  tests included.
- [ ] **Step 5: Commit** `fix(stats): one entry per track; retries and late results update it (F13)`.

### Task 2: End-of-run disk check is the summary's truth

**Files:**
- Modify: `karaoke_automator.py` (`__init__`, `_process_song_with_tracks`,
  `_queue_missing_track_files`, `_missing_track_files`,
  `_flag_missing_track_files`, `_display_failure_summary`,
  `_download_single_track_direct_api`, `_record_skip_due_to_cascade_abort`,
  `_record_failed_download`)
- Create: `tests/automator_helpers.py` (repo pattern:
  `from tests.yaml_test_helpers import …` in `tests/unit/test_config.py:7`).
- Test: `tests/unit/test_run_outcome.py` (new); update
  `tests/unit/test_missing_track_files.py`

**Interfaces:**
- Consumes: Task 1's `mark_track_failed`.
- Produces (on `KaraokeVersionAutomator`, all initialised in `__init__`
  next to `_song_tracks`):
  - `self._track_reasons: dict[tuple[str, int], str]` keyed by
    `(song['url'], track['index'])`;
  - `self._final_missing: list[tuple[dict, dict, str]]` — `(song, track, reason)`;
  - `self._song_failures: list[tuple[dict, str]]` — `(song, reason)`
    (written by Task 3, read here);
  - `self._flag_error: str | None` — set when the end-of-run check itself
    raises; the summary then prints `❌ COULD NOT CHECK FILES: <error>` and
    is unclean;
  - `self._abort_reason: str | None` — set by Task 3/5 when the run ended
    early (exception or interrupt); the summary then prints
    `❌ RUN STOPPED EARLY: <reason>` and is unclean (songs not reached
    aren't registered, so without it an early stop could look clean);
  - `_note_track_failure(song: dict, track: dict, reason: str) -> None` —
    stores the reason only; no logging, no stats;
  - `_register_song_tracks(song: dict, tracks: list) -> None` (appends
    `(song, tracks)` to `_song_tracks`, full list; `_limit_tracks` is
    applied when checking);
  - `_missing_track_files(song, tracks, downloaded_only: bool = True) -> list`;
  - `_flag_missing_track_files() -> None` (rebuilds `_final_missing`;
    marks each in stats);
  - `_display_failure_summary() -> bool` (True when clean).
- `tests/automator_helpers.py`: `SONG`, `DRUMS`, `BASS` (moved from
  `test_missing_track_files.py`) and `make_automator() -> KaraokeVersionAutomator`
  (today's `automator` fixture body, built with `__new__`), which also
  sets `track_manager = MagicMock()`, `file_manager = MagicMock()`,
  `show_progress = True`, and every new attribute from Tasks 2–3 to its
  empty value (`{}`, `[]`, `None` for `_flag_error`/`_abort_reason`,
  `_run_stopped = False`).
  `song_dir` stays a fixture in each test file that needs it (a fixture
  can't live in a plain module); both test files keep a thin `automator`
  fixture calling `make_automator()`.

- [ ] **Step 1: Move** the constants and fixture body to
  `tests/automator_helpers.py`; run `test_missing_track_files.py`; expect
  PASS (pure move).
- [ ] **Step 2: Write failing tests** in `test_run_outcome.py`
  (`MixGenTimeout` etc. from `packages.download_management.direct_api.direct_downloader`):
  - `test_direct_api_failure_is_listed_with_its_reason`: registered song
    `[DRUMS, BASS]`, `Drum Kit.mp3` on disk, Bass's direct-API call raises
    `MixGenTimeout("slow")` through `_download_single_track_direct_api`
    (mock the downloader as `test_direct_api_failure_does_not_count_as_downloaded`
    in `test_missing_track_files.py` does); after
    `_flag_missing_track_files()`, `_final_missing` names Bass with a
    reason containing `slow`; `_display_failure_summary()` returns False
    and its stdout lacks `All tracks downloaded successfully`.
  - `test_cascade_skipped_track_is_listed`: `_record_skip_due_to_cascade_abort`
    then flag → listed, reason mentions `consecutive`.
  - `test_cascade_skip_of_a_track_already_on_disk_counts_as_present`:
    `Bass.mp3` exists → `_record_skip_due_to_cascade_abort` calls
    `_record_skip_existing` (stats success), nothing listed.
  - `test_counted_downloaded_but_file_gone_is_listed`: `_mark_downloaded`
    for Bass, no file → reason `no .mp3 at end of run`.
  - `test_stats_get_the_sanitized_name`: sanitizer mock maps
    `"Synth 1/2"` → `"Synth 1_2"`; that track missing →
    `stats.mark_track_failed` called with `(SONG["name"], "Synth 1_2", <index>, "no .mp3 at end of run")`,
    and the summary prints `Synth 1/2`.
  - `test_all_files_present_prints_success`: both `.mp3` present →
    returns True, stdout contains `✅ All tracks downloaded successfully!`.
  - `test_tracks_beyond_max_tracks_are_not_expected`: `max_tracks_per_song = 1`,
    only Drum Kit on disk → clean.
  - `test_song_is_registered_before_its_tracks_download`: order check like
    `test_check_runs_after_downloads_and_before_tier1_retry`:
    `_register_song_tracks` after `_start_song_tracking`, before
    `_download_all_tracks`.
  - `test_song_failure_alone_makes_summary_unclean`: `_song_failures =
    [(SONG, "no tracks found")]` → returns False, stdout names the song and
    reason.
  - `test_flag_error_makes_summary_unclean`: `_flag_error = "volume gone"`,
    nothing else → returns False, stdout contains `COULD NOT CHECK FILES`.
  - `test_abort_reason_makes_summary_unclean`: `_abort_reason =
    "interrupted"`, nothing else → returns False, stdout contains
    `RUN STOPPED EARLY` and lacks `All tracks downloaded successfully`.
  - `test_flagging_twice_lists_each_track_once`: call
    `_flag_missing_track_files()` twice → Bass once.
- [ ] **Step 3: Update `test_missing_track_files.py`** to the new contract:
  `test_tracks_are_remembered_for_the_end_of_run_check` → calls
  `_register_song_tracks` and asserts `_song_tracks`;
  `test_still_missing_at_end_of_run_is_a_permanent_failure` and
  `test_permanent_failure_is_not_flagged_twice` assert on `_final_missing`
  (each missing track exactly once) instead of attempt-3 entries;
  `test_check_runs_after_downloads_and_before_tier1_retry` adds
  `_register_song_tracks` to its stubbed steps. Per-song tests
  (`test_track_never_counted_as_downloaded_is_not_queued` and the rest of
  that section) stay unchanged: Tier 1 targets don't change.
- [ ] **Step 4: Run; expect FAIL** for the new tests.
- [ ] **Step 5: Implement.**
  - `_process_song_with_tracks`: `_register_song_tracks` right after
    `_start_song_tracking`; `_queue_missing_track_files` no longer appends.
  - `_missing_track_files(…, downloaded_only=True)`: per-song queueing
    keeps today's filter; with `False`, every limited track without its
    `.mp3`, ignoring `failed_downloads`.
  - `_flag_missing_track_files`: rebuilds `_final_missing` from
    `downloaded_only=False` over `_song_tracks`; reason from
    `_track_reasons` or `"no .mp3 at end of run"`; for each,
    `stats.mark_track_failed(song['name'], self.sanitize_filename(track['name']), track['index'], reason)`;
    no longer appends to `failed_downloads`.
  - `_note_track_failure` call sites: `_download_single_track_direct_api`'s
    `TrackMismatchError` except → `f"direct-API wrong-track render: {e}"`;
    its other except → `f"direct-API: {e}"`; cascade skip →
    `"skipped after consecutive direct-API failures"` (if the `.mp3`
    exists, `_record_skip_existing` instead; else the note plus
    `stats.mark_track_failed(…, same reason)` replacing
    `record_track_completion`); `_record_failed_download` → its `reason`.
    The last reason wins; a track with its `.mp3` is never listed, so a
    stale reason can't show.
  - `_display_failure_summary`: clean iff `_final_missing` and
    `_song_failures` are empty and `_flag_error` and `_abort_reason` are
    None. Clean: today's
    success output (print when `show_progress`, else log). Unclean
    (print when `show_progress`, always `logging.error`):
    ```
    ❌ MISSING TRACKS (N):
      - <track['name']> (<song name>): <reason>
    ❌ FAILED SONGS (M):
      - <song name> (<song url>): <reason>
    ❌ COULD NOT CHECK FILES: <error>
    ❌ RUN STOPPED EARLY: <reason>
    ```
    Omit a block that is empty.
- [ ] **Step 6: Run the unit suite; expect PASS.**
- [ ] **Step 7: Commit** `fix: end-of-run summary checks every expected track on disk (F1)`.

### Task 3: Song-level failures; only the run-stoppers stop the run

**Files:**
- Modify: `karaoke_automator.py` (`run_automation`, `_process_single_song`,
  `_handle_no_tracks_found`, `_download_single_track`,
  `_attempt_track_download`; module constant)
- Test: `tests/unit/test_run_outcome.py`; update
  `tests/unit/test_missing_track_files.py`,
  `tests/unit/test_bot_challenge.py`

**Interfaces:**
- Consumes: Task 1's `mark_song_failed`; Task 2's `_song_failures`,
  `_flag_error`, `_flag_missing_track_files`, `_display_failure_summary() -> bool`.
- Produces: module constant
  `CHROME_GONE = (InvalidSessionIdException, NoSuchWindowException)`;
  `_record_song_failure(song: dict, reason: str) -> None` (appends to
  `_song_failures`, calls `stats.mark_song_failed`; no logging: the
  summary reports it); `self._run_stopped: bool` (in `__init__` and
  `make_automator`); `_finish_run(failed: bool) -> bool`;
  `run_automation() -> bool` (True only when the summary is clean).

Tests calling `run_automation` stub `_setup_automation_session`,
`load_songs_config` and `_generate_final_reports`; tests calling
`_process_single_song` stub `_verify_login_session` and
`get_available_tracks`.

- [ ] **Step 1: Write failing tests:**
  - `test_song_error_is_recorded_and_next_song_runs`: two songs, first
    `_process_single_song` raises `RuntimeError("boom")` → second still
    called; `_song_failures` has song 1 with `boom`; returns False.
  - `test_chrome_gone_stops_the_run`: three songs, second raises
    `InvalidSessionIdException` → third never processed, recorded as
    `"not attempted (browser closed)"`; `_retry_all_failures` not called
    even with a queued attempt-2 entry; returns False.
  - `test_unsolved_bot_check_stops_the_run`: same with
    `BotChallengeError("bot check")` → song 2 reason starts
    `bot check not solved`, song 3 `"not attempted (bot check)"`.
  - `test_no_tracks_found_is_a_song_failure`: `get_available_tracks`
    returns `[]` → `_song_failures` reason `"no tracks found"`.
  - `test_relogin_failure_is_a_song_failure`: `_verify_login_session`
    False → reason `"re-login failed"`, tracks never fetched,
    `_process_single_song` still returns False.
  - `test_browser_download_reraises_chrome_gone`: `download_manager.download_current_mix`
    raises `NoSuchWindowException` in `_download_single_track` (`solo_track`
    and `ensure_only_track_active` mocked, solo True) → raises; same for
    `_attempt_track_download`.
  - `test_song_that_raises_lists_only_its_unfinished_tracks`:
    `_process_song_with_tracks` runs with `_download_all_tracks` stubbed to
    write `Drum Kit.mp3` then raise `RuntimeError("mid-song")` → after
    `run_automation`, `_final_missing` lists Bass only and `_song_failures`
    has the song with `mid-song`.
  - `test_no_tracks_found_leaves_one_stats_entry`: real `StatsReporter`
    as `stats`; `_handle_no_tracks_found(SONG)` →
    `len(stats.songs_data) == 1`, its `song_failure == "no tracks found"`,
    status `'failed'`.
  - `test_outer_exception_prints_no_success_line`: `load_songs_config`
    returns `[SONG]`, `_setup_automation_session` True, the song loop's
    Tier 2 call raises `RuntimeError("late")` (queue one attempt-2 entry,
    `_retry_all_failures` raising); real summary → returns False, stdout
    contains `RUN STOPPED EARLY` and `late`, lacks the success line.
  - `test_clean_run_returns_true`: one song, all files present → True.
    **Pinning test: passes before and after.**
- [ ] **Step 2: Run; expect FAIL** (except the pinning test).
- [ ] **Step 3: Implement.**
  - `run_automation` loops songs inside `try/except` per song:
    `CHROME_GONE` → reason `f"browser closed: {e}"`, rest
    `"not attempted (browser closed)"`; `BotChallengeError` → reason
    `f"bot check not solved: {e}"`, rest `"not attempted (bot check)"`;
    both set `_run_stopped` and break. Other `Exception` → record
    `f"unexpected error: {e}"` and continue. A song that raised doesn't get
    `stats.finish_song`. Skip Tier 2 when `_run_stopped`.
  - `_finish_run(failed, abort_reason=None)`: sets `_abort_reason` when
    given, then flag missing (on exception set
    `_flag_error = str(e)`), summary, the `final_cleanup_pass` call
    unchanged (fix 3 deletes it), `_generate_final_reports(failed=failed)`;
    returns `(summary_result is True) and not failed`. `failed` is True on
    the outer-exception path (`abort_reason=f"run failed: {e}"`) and the
    interrupt path (Task 5). The normal-path call sits
    after, and outside, the `try` that catches exceptions and
    `KeyboardInterrupt` (Task 5), so `_finish_run` never runs twice.
  - `_setup_automation_session` failing or an empty song list keep
    today's `return False` without a summary (no songs reached).
  - `_process_single_song` records `"re-login failed"` (and still returns
    False); `_handle_no_tracks_found` records `"no tracks found"` **after**
    its existing `stats.start_song`/`finish_song` pair (so stats keep one
    entry for the song), and its existing `logging.error` stays
    (`test_automation_workflow.py:398` asserts it is called once).
  - `_download_single_track` and `_attempt_track_download`: `except
    CHROME_GONE: raise` before `except Exception` (F25).
  - Known limitations (recorded in Task 6): a dead Chrome seen by
    `is_logged_in` comes back as "re-login failed" per song, because
    `@validation_safe` → `selenium_safe` catches every `Exception`
    (`packages/utils/error_handling.py:43-50`); a dead chromedriver raises
    plain `WebDriverException`/urllib3 errors, so each later song is an
    "unexpected error". Both end unclean.
- [ ] **Step 4: Update existing tests** (each stub returned `None` or a
  `Mock`, which `_finish_run` now reads as unclean):
  - `test_missing_track_files.py::test_end_of_run_check_runs_before_the_failure_summary`:
    summary stub `lambda: calls.append("summary") or True`; still asserts
    `True` and the call order.
  - `test_missing_track_files.py::test_end_of_run_check_also_runs_when_a_later_song_crashes`
    → rename to `test_failing_end_of_run_check_does_not_hide_the_summary`;
    the song crash is now caught per song; the `flag` stub still raises
    `OSError`; set `automator.file_manager = MagicMock()` (from
    `make_automator`); assert `calls == ["flag", "summary"]`,
    `automator._flag_error` contains `volume gone`, and a False return.
  - `test_bot_challenge.py::test_challenge_stops_the_batch`: summary stub
    `Mock(return_value=False)`; still asserts `call_count == 1` and False.
- [ ] **Step 5: Run the unit suite; expect PASS.**
- [ ] **Step 6: Commit** `fix: record song failures and keep going; stop on Chrome gone or unsolved CAPTCHA (F2, F3, F25)`.

### Task 4: Retry queue keeps an entry until its retry succeeds

**Files:**
- Modify: `karaoke_automator.py` (`_retry_song_failures`, `_retry_all_failures`)
- Test: `tests/unit/test_run_outcome.py`

**Interfaces:**
- Consumes: `CHROME_GONE`, `_run_stopped`, `_note_track_failure` (Tasks 2–3).

Entries are dicts `{song, track, attempt, reason}`; attempt 1 = waiting
for Tier 1, 2 = waiting for Tier 2, 3 = permanent.

- [ ] **Step 1: Write failing tests:**
  - `test_tier1_retry_that_raises_keeps_the_entry`: attempt-1 entry;
    `_attempt_track_download` raises `RuntimeError` → propagates (the
    per-song catch handles it); the entry is still in `failed_downloads`.
  - `test_tier2_retry_that_raises_moves_on`: two attempt-2 entries, first
    retry raises `RuntimeError("x")`, second succeeds → second removed,
    first stays with `attempt == 3`, `_track_reasons` for it contains `x`.
  - `test_tier2_stops_on_a_run_stopper` (parametrize
    `InvalidSessionIdException`, `BotChallengeError`): first retry raises
    it → second not attempted, its `_track_reasons` value starts
    `not retried (`, `_run_stopped` True, no exception escapes.
  - `test_failed_retry_notes_reason`: Tier 1 retry returns False →
    `attempt == 2`, `_track_reasons` value `"browser retry failed"`.
  - `test_successful_retry_removes_entry`: both tiers. **Pinning test:
    passes before and after.**
- [ ] **Step 2: Run; expect FAIL** (except the pinning test).
- [ ] **Step 3: Implement.** Both tiers iterate a snapshot and remove an
  entry only after a successful attempt; on `False`, bump `attempt` in
  place (1 → 2, 2 → 3, as today) and note `"browser retry failed"`.
  Tier 2 catches per entry: `CHROME_GONE` or `BotChallengeError` → set
  `_run_stopped`, one `logging.error` naming the cause, note
  `"not retried (browser closed)"` / `"not retried (bot check)"` on every
  entry not yet tried, stop; other `Exception` → note `f"retry error: {e}"`,
  `attempt = 3`, continue. Entries left at attempt 1 (a Tier 1 retry or
  the song raised) are never retried by Tier 2; the disk check still lists
  their tracks.
- [ ] **Step 4: Run the unit suite; expect PASS.**
- [ ] **Step 5: Commit** `fix: retry queue drops an entry only on success (F4)`.

### Task 5: Exit code and Ctrl-C

**Files:**
- Modify: `karaoke_automator.py` (`run_automation`, `__main__` block)
- Test: `tests/unit/test_run_outcome.py`

**Interfaces:**
- Consumes: Task 3's `_finish_run` and `run_automation() -> bool`.
- Produces (module functions in `karaoke_automator.py`):
  `_interrupt_handler(signum, frame) -> None` (raises `KeyboardInterrupt`);
  `_ignore_signals() -> None` (sets SIGINT and SIGTERM to `signal.SIG_IGN`);
  `exit_code_for(ok: bool | None, interrupted: bool) -> int`.

- [ ] **Step 1: Write failing tests:**
  - `test_interrupt_handler_raises_keyboard_interrupt`.
  - `test_ignore_signals_sets_sig_ign` (patch `signal.signal`; assert both
    calls).
  - `test_exit_codes`: `exit_code_for(True, False) == 0`,
    `exit_code_for(False, False) == 1`, `exit_code_for(None, False) == 1`,
    `exit_code_for(False, True) == 130`.
  - `test_keyboard_interrupt_prints_summary_once_then_propagates`: a
    song's processing raises `KeyboardInterrupt` → `pytest.raises(KeyboardInterrupt)`;
    summary stub called exactly once; reports called with `failed=True`;
    `_abort_reason` starts `interrupted`.
- [ ] **Step 2: Run; expect FAIL** (`ImportError` / missing behaviour).
- [ ] **Step 3: Implement.** `run_automation` catches `KeyboardInterrupt`
  around the song loop and Tier 2:
  `_finish_run(failed=True, abort_reason="interrupted (Ctrl-C/SIGTERM); later songs not attempted")`,
  then re-raise. Songs not reached are not recorded. `__main__`: register
  `_interrupt_handler` for SIGINT and SIGTERM (it no longer quits Chrome;
  the existing `finally` block does); initialise `ok = None`,
  `interrupted = False` before the `try`; `ok = automator.run_automation()`
  (the `--force-login` wrapper already returns a bool); `except
  KeyboardInterrupt: interrupted = True`; the existing `except Exception`
  keeps logging and `sys.exit(1)`; the `finally` block calls
  `_ignore_signals()` first, so a second Ctrl-C can't abandon
  `chrome_manager.quit()`, and ends by restoring `signal.SIG_DFL` for
  both, so a hung exit (the 90 s worker below) can still be interrupted;
  after the `finally`, `sys.exit(exit_code_for(ok, interrupted))`. Since Phase 2 `__main__`
  only ever calls `run_automation`, so `ok is None` means an exception.
  The three bare `except:` in `download_manager.py:902-913` can't swallow
  the interrupt: they run in the completion-monitor worker thread, and
  Python delivers signals to the main thread (findings doc § Rejected).
  That worker is non-daemon (`download_manager.py:446-450`), so after a
  Ctrl-C during a browser download the process can take up to
  `DOWNLOAD_MAX_WAIT` (90 s) to exit (recorded in Task 6).
- [ ] **Step 4: Run the unit suite; then
  `/Users/victorbrilon/Code/kv-downloader/bin/python karaoke_automator.py --help`;
  expect exit 0.**
- [ ] **Step 5: Commit** `fix: exit code reflects the summary; Ctrl-C prints it (F24)`.

### Task 6: Docs, decisions, and pruning the plan

**Files:**
- Modify: `docs/architecture.md` (§ fallback chain and retry tiers, lines
  ~113–130), `docs/known-issues.md`, `README.md` (§ "4. Run the
  Downloader", ~line 92: what the summary shows and exit codes 0/1/130),
  `docs/validation/smoke-test-recipe.md` (runner and pass criteria),
  `docs/site-flow/2026-10-13-fastly-bot-challenge.md` (only if it now
  disagrees; the stop behaviour is unchanged), `docs/decisions.md`,
  `docs/investigations/2026-12-19-codebase-review-findings.md` (fix order),
  `docs/plans/2026-12-19-REVIEW_PLAN.md` (Glossary line "Failure summary vs
  stats report"; STATUS line), `CLAUDE.md` (test count).
- Deleted by the executor after Verification (see Step 7's note):
  this plan and `docs/plans/2026-12-20-honest-reporting-design.md`.

- [ ] **Step 1: `docs/known-issues.md`.** In "Finished tracks can revert to
  temp names": update the intro sentence (detection is now the end-of-run
  disk check over every expected track) and delete the gaps this fixes
  (the song-raises item and the stats-N/N item). Add one entry,
  "Honest-reporting limits", with: a `.mp3` from an earlier run counts as
  present (key case: fix 4); a track that `discover_tracks` drops
  (`track_manager.py:151-153`) or an invalid `songs.yaml` entry
  (`config_manager.py:96-97`) is never expected; two tracks with the same
  sanitized name share one file, so the second is reported present (the
  one case where these limits still print the success line); a browser download renamed then failing
  validation is "present" on disk but failed in stats; a dead Chrome seen
  by `is_logged_in` reads "re-login failed" per song; exit after Ctrl-C
  can lag up to 90 s during a browser download; a raw `requests` error is
  a whole-song failure until fix 2 wraps it.
- [ ] **Step 2: `docs/decisions.md`**, new entry "2026-12-20: honest
  end-of-run reporting (Phase 3 fix 1)": disk check is the summary's
  truth; a song's unexpected error is recorded and the run continues;
  Chrome gone and an unsolved CAPTCHA stop the run; exit codes 0/1/130.
  Each with its why (one line).
- [ ] **Step 3: Findings doc and review plan.** Fix-order item 1 lists
  F1–F4, F13, F24, F25 (and says F2's `requests` wrapping is left to item
  2); remove F25 from item 6. Review plan Glossary: the summary is built
  from the end-of-run disk check (`_flag_missing_track_files`), not from
  `failed_downloads`. STATUS line: "Fix 1 (honest reporting) merged in
  PR #<n>; next: fix 2." (the executor fills `<n>` before merging).
- [ ] **Step 4: Smoke recipe.** The runner's bare `a.run_automation()`
  (`smoke-test-recipe.md:62`) changes to `ok = a.run_automation()`
  and ends with `sys.exit(ka.exit_code_for(ok, False))` after its
  `finally`; Pass criteria add "summary prints the success line and the
  runner exits 0".
- [ ] **Step 5: Run the `doc-drift` skill** over the claims about what
  changed (summary, failure reporting, stats, exit codes, Ctrl-C) and fix
  what it finds in the files above; update the CLAUDE.md test count to the
  suite's new total, dated.
- [ ] **Step 6: Lint:** `/Users/victorbrilon/Code/kv-downloader/bin/ruff check --statistics karaoke_automator.py packages/progress/stats_reporter.py tests/`
  in the worktree and in the primary checkout (`main`): the worktree shows
  no ruff rule code with a higher count than `main` (baseline: 22 E402,
  1 E741).
- [ ] **Step 7: Commit** `docs: honest reporting — known limits, decisions, smoke runner`.
- The plan and design doc are deleted by the executor as the last commit
  before merge, after Verification below (`git rm`; nothing in them is
  needed once Steps 1–3 have recorded the limits and decisions).

## Verification (executor, after Task 6)

- Unit suite PASS; `--help` exits 0; ruff as Task 6 Step 6.
- Offline forced-failure check (the spec's): the unit tests that drive
  `run_automation` through song errors, run-stoppers, missing files and
  `KeyboardInterrupt` (Tasks 2–5) are that check; the `__main__` exit path
  and the second-Ctrl-C guard are checked by reading at Gate 2.
- Gate 2 code review (review plan § Review gates).
- Live smoke run per `docs/validation/smoke-test-recipe.md` (with Task 6's
  runner), after the user OKs the song: the success line prints and the
  runner exits 0.
- NOT TESTED live: exit 1 and exit 130 (would need forced failures).
- Then delete this plan and the design doc (Task 6, Step 7 note), push,
  PR, merge.
