# Honest end-of-run reporting: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a run names every track not on disk and every song it couldn't
process, prints "All tracks downloaded successfully!" only when that is
true, keeps going after one song's error, and exits non-zero when anything
is missing.

**Architecture:** the summary's truth is the song folder: at the end of the
run every expected track is checked for `<sanitized name>.mp3`. Failure
paths only record a reason string for the summary. Song-level failures go
in their own list. `failed_downloads` stays what it is today: the retry
queue, nothing more. Stats keep one entry per track.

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
  output redirected to a file, never piped into `tail`/`head`.
- Background, if needed: review plan `docs/plans/2026-12-19-REVIEW_PLAN.md`
  § Glossary (Tier 1/2, cascade abort, 503 switch) and § Review gates.
- The executor pushes, opens one PR and merges per the review plan's
  Merging rule; implementers only commit.
- No change to how a track downloads, which path it takes, the cascade
  abort, the 503 switch, or the Tier 1/Tier 2 retry targets. Direct-API
  failures stay un-retried via the browser.
- Success line text stays exactly `✅ All tracks downloaded successfully!`.
- Exit codes: 0 clean, 1 anything missing or failed, 130 on SIGINT/SIGTERM.
- Write code with Write/Edit only; no extracting code from this plan with
  shell tools. Never run anything live; the smoke run is the executor's,
  after the user's OK.
- Format only lines you touch (no repo-wide `ruff format`, decision
  2026-12-19 #2); `ruff check` on touched files must add no new errors.

## Review Focus

1. **A song raises after some tracks downloaded:** its finished tracks are
   not listed; its unfinished ones are, plus a song-failure line. (Task 3)
2. **Chrome dies mid-song:** the run stops, Tier 2 is skipped (it would
   raise again), the current song is a song failure, later songs are listed
   "not attempted", exit 1. (Task 3)
3. **A reverted rename:** a track counted as downloaded whose `.mp3` is gone
   at the end is listed with reason "no .mp3 at end of run" and counted
   failed in the stats. (Task 2)
4. **`--max-tracks N`:** tracks beyond N are never expected, never listed.
   (Task 2)
5. **Ctrl-C during a download:** the summary for what was reached prints,
   Chrome still quits, exit 130. (Task 5)

---

### Task 1: Stats keep one entry per track

**Files:**
- Modify: `packages/progress/stats_reporter.py`
- Test: `tests/unit/test_stats_reporter.py`

**Interfaces:**
- Produces: `StatsReporter.mark_track_failed(song_name: str, track_name: str, track_index: int, error_message: str) -> None`;
  `record_track_start` and `record_track_completion` keep their signatures.

- [ ] **Step 1: Write failing tests** (in `TestStatsReporter`):
  - `test_restart_of_same_track_is_not_a_new_attempt`: start song (1
    track); `record_track_start` twice for "Bass"; complete success →
    `total_tracks_attempted == 1`, `total_tracks_completed == 1`,
    `len(song['tracks']) == 1`.
  - `test_failed_then_succeeded_track_counts_as_completed_only`: start,
    complete failure, start, complete success → completed 1, failed 0;
    song `completed_tracks == 1`, `failed_tracks == 0`; after
    `finish_song`, status `'completed'`.
  - `test_completed_twice_counts_once`: start, success, success →
    completed 1.
  - `test_mark_track_failed_overrides_completed`: start, success, then
    `mark_track_failed(..., "no .mp3 at end of run")` → completed 0,
    failed 1, track status `'failed'`, error message stored.
  - `test_mark_track_failed_without_start_creates_entry`: no
    `record_track_start`; `mark_track_failed` → attempted 1, failed 1.
  - `test_song_with_zero_tracks_is_failed`: `start_song(..., 0)`,
    `finish_song` → status `'failed'`.
  - `test_report_recomputes_status_after_late_result`: finish song with one
    failed track, then start+success that track (Tier 2) →
    `generate_final_report()` contains `Fully Completed: 1`.
- [ ] **Step 2: Run them; expect FAIL** (counts 2, status `partial`, no
  `mark_track_failed`).
- [ ] **Step 3: Implement.** Today a track entry is a dict in the list
  `song_data['tracks']`, found by name (`_get_track_data`); counters are
  `song_data['completed_tracks'|'failed_tracks']` and
  `total_tracks_completed|failed`. One private helper,
  `_clear_outcome(song_data, track_data)`, undoes the entry's counter
  (song and total) when its status is `'completed'` or `'failed'`.
  `record_track_start`: on an existing entry, call `_clear_outcome`, then
  reset `start_time` and status `'in_progress'`; increment
  `total_tracks_attempted` only for a new entry. `record_track_completion`:
  call `_clear_outcome` before applying the new outcome (covers two
  completions with no start between). `mark_track_failed`: create the
  entry if missing (counts as attempted), then a failed completion with
  `error_message` (overwrites any earlier message); `track_index` is stored
  on a new entry only. A song never started in stats: no-op, as today. Song status
  comes from one helper `_song_status(song_data) -> str` (`'failed'` if
  `track_count == 0` or nothing completed, `'completed'` if no failed,
  else `'partial'`), used by `finish_song`, `generate_final_report` and
  `save_detailed_report`.
- [ ] **Step 4: Run `tests/unit/test_stats_reporter.py`; expect PASS**, old
  tests included.
- [ ] **Step 5: Commit** `fix(stats): one entry per track; retries and late results update it (F13)`.

### Task 2: End-of-run disk check is the summary's truth

**Files:**
- Modify: `karaoke_automator.py` (`__init__`, `_process_song_with_tracks`,
  `_queue_missing_track_files`, `_missing_track_files`,
  `_flag_missing_track_files`, `_display_failure_summary`,
  `_download_single_track_direct_api`, `_record_skip_due_to_cascade_abort`,
  `_record_failed_download`, both retry tiers)
- Create: `tests/automator_helpers.py` (repo pattern: helpers live in
  `tests/*.py` and are imported as `from tests.automator_helpers import …`).
  Move into it the `SONG`/`DRUMS`/`BASS` constants and the body of the
  `automator` fixture as `make_automator() -> KaraokeVersionAutomator`
  (built with `__new__`, as today), which also sets every new attribute
  below to its empty value (`{}`, `[]`, `False`, `None`) and
  `show_progress = True`. Both test files keep thin `automator`/`song_dir`
  fixtures that call it.
- Test: `tests/unit/test_run_outcome.py` (new); update
  `tests/unit/test_missing_track_files.py`

**Interfaces:**
- Produces (on `KaraokeVersionAutomator`):
  - `self._track_reasons: dict[tuple[str, int], str]` keyed by
    `(song['url'], track['index'])`;
  - `self._final_missing: list[tuple[dict, dict, str]]` — `(song, track, reason)`;
  - `self._song_failures: list[tuple[dict, str]]` — `(song, reason)`
    (written by Task 3, read here);
  - `self._flag_error: str | None` — set when the end-of-run check itself
    raises; the summary then prints `❌ COULD NOT CHECK FILES: <error>` and
    is unclean (a check that didn't run never yields the success line);
  - all of these are initialised in `__init__` next to `_song_tracks`;
  - `_note_track_failure(song: dict, track: dict, reason: str) -> None`;
  - `_register_song_tracks(song: dict, tracks: list) -> None` (appends to
    `_song_tracks`);
  - `_missing_track_files(song, tracks, downloaded_only: bool = True) -> list`;
  - `_flag_missing_track_files() -> None` (fills `_final_missing`; marks
    each in stats via `mark_track_failed`);
  - `_display_failure_summary() -> bool` (True when clean).

- [ ] **Step 1: Move the constants and fixture body** to
  `tests/automator_helpers.py`; run `test_missing_track_files.py`; expect
  PASS (pure move). `MixGenTimeout`, `MP3FetchError` etc. come from
  `packages.download_management.direct_api.direct_downloader`.
- [ ] **Step 2: Write failing tests** in `test_run_outcome.py`:
  - `test_direct_api_failure_is_listed_with_its_reason`: registered song
    `[DRUMS, BASS]`, `Drum Kit.mp3` on disk, Bass's direct-API call raises
    `MixGenTimeout("slow")` through `_download_single_track_direct_api`
    (mock the downloader as `test_direct_api_failure_does_not_count_as_downloaded`
    does);
    after `_flag_missing_track_files()`, `_final_missing` names Bass with a
    reason containing `slow`; `_display_failure_summary()` returns False
    and its stdout lacks `All tracks downloaded successfully`.
  - `test_cascade_skipped_track_is_listed`: `_record_skip_due_to_cascade_abort`
    then flag → listed, reason mentions `consecutive`; `stats.mark_track_failed`
    called for it.
  - `test_counted_downloaded_but_file_gone_is_listed`: `_mark_downloaded`
    for Bass, no file → reason `no .mp3 at end of run`, and
    `stats.mark_track_failed` called with `(SONG["name"], "Bass", 2, "no .mp3 at end of run")`.
  - `test_flag_error_makes_summary_unclean`: `_flag_error = "volume gone"`,
    nothing else → returns False, stdout contains `COULD NOT CHECK FILES`.
  - `test_flagging_twice_lists_each_track_once`: call
    `_flag_missing_track_files()` twice → Bass once (it rebuilds
    `_final_missing`, never appends to it).
  - `test_all_files_present_prints_success`: both `.mp3` present →
    returns True, stdout contains `✅ All tracks downloaded successfully!`.
  - `test_tracks_beyond_max_tracks_are_not_expected`: `max_tracks_per_song = 1`,
    only Drum Kit on disk → clean.
  - `test_song_is_registered_before_its_tracks_download`: order check like
    the existing `test_check_runs_after_downloads_and_before_tier1_retry`:
    `_register_song_tracks` before `_download_all_tracks`.
  - `test_song_failure_alone_makes_summary_unclean`: `_song_failures =
    [(SONG, "no tracks found")]` → returns False, stdout names the song and
    reason.
- [ ] **Step 3: Update `test_missing_track_files.py`** to the new contract:
  `test_tracks_are_remembered_for_the_end_of_run_check` asserts via
  `_register_song_tracks`; `test_still_missing_at_end_of_run_is_a_permanent_failure`
  and `test_permanent_failure_is_not_flagged_twice` assert on
  `_final_missing` (each missing track exactly once) instead of attempt-3
  entries. The per-song tests (`…never_counted_as_downloaded_is_not_queued`
  etc.) stay unchanged: Tier 1 targets don't change.
- [ ] **Step 4: Run; expect FAIL.**
- [ ] **Step 5: Implement.**
  - `_process_song_with_tracks`: call `_register_song_tracks` right after
    `_start_song_tracking`; `_queue_missing_track_files` no longer appends.
  - `_missing_track_files(…, downloaded_only=True)`: per-song queueing keeps
    today's filter; with `False`, every limited track without its `.mp3`,
    ignoring `failed_downloads`.
  - `_flag_missing_track_files`: `downloaded_only=False` over
    `_song_tracks`; each `(song, track, reason)` once, reason from
    `_track_reasons` or `"no .mp3 at end of run"`; it no longer appends to
    `failed_downloads`.
  - `_note_track_failure` call sites, with these reasons:
    `_download_single_track_direct_api` excepts → `f"direct-API wrong-track render: {e}"` /
    `f"direct-API: {e}"`; cascade skip → `"skipped after consecutive direct-API failures"`
    (and `stats.mark_track_failed` instead of `record_track_completion`);
    `_record_failed_download` → its `reason`; a retry that returns False →
    `"browser retry failed"` (added to the tiers in Task 4). The last
    reason wins and is never cleared: a track with its `.mp3` is never
    listed, so a stale reason can't show. The sanitized name is what's
    checked on disk; the summary prints `track['name']`.
  - Known limitation, not fixed here: a `.mp3` left by an earlier run counts
    as present (as the re-run skip already assumes). The key-change case is
    fix 4's (decision "Phase 3 review outcome" #2).
  - `_display_failure_summary`: clean iff `_final_missing` and
    `_song_failures` are both empty and `_flag_error` is None. The success
    line keeps today's behaviour (print when `show_progress`, else log). Unclean output (print when
    `show_progress`, always `logging.error`):
    ```
    ❌ MISSING TRACKS (N):
      - <track name> (<song name>): <reason>
    ❌ FAILED SONGS (M):
      - <song name> (<song url>): <reason>
    ```
    Omit a heading whose list is empty.
- [ ] **Step 6: Run the unit suite; expect PASS.**
- [ ] **Step 7: Commit** `fix: end-of-run summary checks every expected track on disk (F1)`.

### Task 3: Song-level failures; one song's error doesn't stop the run

**Files:**
- Modify: `karaoke_automator.py` (`run_automation`, `_process_single_song`,
  `_handle_no_tracks_found`, `_download_single_track`,
  `_attempt_track_download`; add module constant)
- Test: `tests/unit/test_run_outcome.py`; update
  `test_end_of_run_check_also_runs_when_a_later_song_crashes` in
  `tests/unit/test_missing_track_files.py`

**Interfaces:**
- Consumes: Task 2's `_song_failures`, `_flag_missing_track_files`,
  `_display_failure_summary() -> bool`.
- Produces: module constant
  `CHROME_GONE = (InvalidSessionIdException, NoSuchWindowException)`;
  `_record_song_failure(song: dict, reason: str) -> None`;
  `self._chrome_gone: bool`; `_finish_run(failed: bool) -> bool`;
  `run_automation() -> bool` (True only when the summary is clean).

- [ ] **Step 1: Write failing tests:**
  - `test_song_error_is_recorded_and_next_song_runs`: two songs, first
    `_process_single_song` raises `RuntimeError("boom")` → second still
    called; `_song_failures` has song 1 with `boom`; `run_automation()`
    returns False.
  - `test_chrome_gone_stops_the_run`: three songs, second raises
    `InvalidSessionIdException` → third never processed and recorded as
    `"not attempted (browser closed)"`; `_retry_all_failures` not called
    even with a queued attempt-2 entry; returns False.
  - `test_no_tracks_found_is_a_song_failure`: `get_available_tracks`
    returns `[]` → `_song_failures` reason `"no tracks found"`.
  - `test_relogin_failure_is_a_song_failure`: `_verify_login_session`
    False → reason `"re-login failed"`, tracks never fetched.
  - `test_browser_download_reraises_chrome_gone`: `download_manager.download_current_mix`
    raises `NoSuchWindowException` in `_download_single_track` (solo
    mocked True) → raises; same for `_attempt_track_download`.
  - `test_clean_run_returns_true`: one song, all files present → True.
  - `test_song_that_raises_lists_only_its_unfinished_tracks` (Review Focus
    1): `_process_song_with_tracks` runs with `_download_all_tracks`
    stubbed to write `Drum Kit.mp3` then raise `RuntimeError("mid-song")`
    → after `run_automation`, `_final_missing` lists Bass only and
    `_song_failures` has the song with `mid-song`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** `run_automation` loops songs inside
  `try/except` per song: `CHROME_GONE` → record the song as
  `f"browser closed: {e}"`, set `_chrome_gone`, record each remaining song
  as `"not attempted (browser closed)"`, break; other `Exception` → record
  `f"unexpected error: {e}"` and continue. A song that raised doesn't get
  `stats.finish_song` (report-time status covers it). Skip Tier 2 when
  `_chrome_gone`. One helper, `_finish_run(failed: bool) -> bool`, ends the
  run on every path: flag missing (on exception set `_flag_error = str(e)`
  instead of failing), summary, the `final_cleanup_pass` call unchanged
  (fix 3 deletes it), `_generate_final_reports(failed=failed)`; returns
  the summary's bool, or False when `failed`. `failed` is True on the
  outer-exception and interrupt paths. `_setup_automation_session` failing
  or an empty song list keep today's `return False` (no songs to report).
  `_process_single_song` records `"re-login failed"`;
  `_handle_no_tracks_found` records `"no tracks found"`.
  `_record_song_failure` appends and logs one `logging.error` line; no
  dedupe needed (each song is recorded on one path).
  Known limitation: a dead Chrome seen by `is_logged_in`/`login` comes back
  as "re-login failed" per song rather than stopping the run; other
  `WebDriverException`s are "unexpected error". Both still end unclean. `_process_single_song` records
  `"re-login failed"`; `_handle_no_tracks_found` records `"no tracks found"`.
  In `_download_single_track` and `_attempt_track_download`, add
  `except CHROME_GONE: raise` before `except Exception` (F25).
- [ ] **Step 4: Rename `test_end_of_run_check_also_runs_when_a_later_song_crashes`**
  to `test_failing_end_of_run_check_does_not_hide_the_summary`. Its body
  stays: the song crash is now caught per song, the `flag` stub still
  raises `OSError`, and it still asserts `calls == ["flag", "summary"]`
  and a False return.
- [ ] **Step 5: Run the unit suite; expect PASS.**
- [ ] **Step 6: Commit** `fix: record song failures and keep going; stop only when Chrome is gone (F2, F3, F25)`.

### Task 4: Retry queue keeps an entry until its retry succeeds

**Files:**
- Modify: `karaoke_automator.py` (`_retry_song_failures`, `_retry_all_failures`)
- Test: `tests/unit/test_run_outcome.py`

**Interfaces:**
- Consumes: `CHROME_GONE`, `_chrome_gone`, `_note_track_failure` (Tasks 2–3).

- [ ] **Step 1: Write failing tests:**
  - `test_tier1_retry_that_raises_keeps_the_entry`: attempt-1 entry;
    `_attempt_track_download` raises `RuntimeError` → the exception
    propagates (the per-song catch handles it) and the entry is still in
    `failed_downloads`.
  - `test_tier2_retry_that_raises_moves_on`: two attempt-2 entries, first
    retry raises `RuntimeError("x")`, second succeeds → second removed,
    first stays with `attempt == 3`, `_track_reasons` for it contains `x`.
  - `test_tier2_stops_when_chrome_gone`: first retry raises
    `InvalidSessionIdException` → second not attempted, `_chrome_gone` True,
    no exception escapes.
  - `test_successful_retry_removes_entry`: both tiers, pinned.
  - `test_failed_retry_notes_reason`: Tier 1 retry returns False →
    `attempt == 2`, `_track_reasons` value `"browser retry failed"`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Entries are dicts `{song, track, attempt,
  reason}`; attempt 1 = waiting for Tier 1, 2 = waiting for Tier 2,
  3 = permanent. Both tiers iterate a snapshot and remove an entry only
  after a successful attempt; on `False`, bump `attempt` in place (Tier 1
  → 2, Tier 2 → 3, as today) and note `"browser retry failed"`. A Tier 1
  retry that raises leaves its entry at attempt 1; Tier 2 won't retry it,
  and the end-of-run disk check lists the track. Tier 2 catches per entry: `CHROME_GONE` → set `_chrome_gone`,
  stop; other `Exception` → `_note_track_failure(…, f"retry error: {e}")`,
  `attempt = 3`, continue.
- [ ] **Step 4: Run the unit suite; expect PASS.**
- [ ] **Step 5: Commit** `fix: retry queue drops an entry only on success (F4)`.

### Task 5: Exit code and Ctrl-C

**Files:**
- Modify: `karaoke_automator.py` (`run_automation`, `__main__` block)
- Test: `tests/unit/test_run_outcome.py`

**Interfaces:**
- Consumes: Task 3's run-ending helper and `run_automation() -> bool`.
- Produces: module function `_interrupt_handler(signum, frame) -> None`
  (raises `KeyboardInterrupt`); `exit_code_for(ok: bool | None, interrupted: bool) -> int`.

- [ ] **Step 1: Write failing tests:**
  - `test_interrupt_handler_raises_keyboard_interrupt`.
  - `test_exit_codes`: `exit_code_for(True, False) == 0`,
    `exit_code_for(False, False) == 1`, `exit_code_for(None, False) == 1`,
    `exit_code_for(True, True) == 130`.
  - `test_keyboard_interrupt_prints_summary_then_propagates`: a song's
    processing raises `KeyboardInterrupt` → summary and reports run, and
    `run_automation` re-raises `KeyboardInterrupt`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** (both functions in `karaoke_automator.py`;
  `interrupted` → 130 whatever `ok` is). `run_automation` catches
  `KeyboardInterrupt` around the song loop and Tier 2: `_finish_run(failed=True)`,
  then re-raise. Songs not reached are not recorded ("what was reached").
  A second Ctrl-C during `_finish_run` simply propagates. `ok` and
  `interrupted` are initialised to `None`/`False` before the `try`.
  Since Phase 2, `__main__` only ever calls `run_automation` (no other CLI
  modes), so `ok is None` means an exception. `__main__`: register `_interrupt_handler`
  for SIGINT and SIGTERM (it no longer quits Chrome; the existing
  `finally` block does), keep `run_automation()`'s result (the
  `--force-login` wrapper already returns a bool), catch
  `KeyboardInterrupt` to set `interrupted`, and after the `finally` block
  call `sys.exit(exit_code_for(ok, interrupted))`. The existing
  `except Exception` keeps `sys.exit(1)`.
- [ ] **Step 4: Run the unit suite; then
  `/Users/victorbrilon/Code/kv-downloader/bin/python karaoke_automator.py --help`;
  expect exit 0.**
- [ ] **Step 5: Commit** `fix: exit code reflects the summary; Ctrl-C prints it (F24)`.

### Task 6: Docs

**Files:**
- Modify: `docs/architecture.md` (§ around lines 112–131: failure handling
  and the summary), `docs/known-issues.md` ("Finished tracks can revert to
  temp names" § Gaps: delete the gaps this fixes, the song-raises and
  stats-N/N items; keep the late-revert, leftover and naming items),
  `README.md` (add exit codes 0/1/130 where it documents running the CLI),
  `CLAUDE.md` (test count).

- [ ] **Step 1: Run the `doc-drift` skill** over the claims about what
  changed (summary, failure reporting, stats, exit codes, Ctrl-C) and fix
  what it finds in the files above.
- [ ] **Step 2: Lint:** `/Users/victorbrilon/Code/kv-downloader/bin/ruff check --statistics karaoke_automator.py packages/progress/stats_reporter.py tests/`
  run in the worktree and in the primary checkout (which is `main`): the
  worktree shows no code with a higher count than `main`.
- Also update the review plan's STATUS line (fix 1 in progress / done) in
  the same commit.
- [ ] **Step 3: Commit** `docs: honest reporting — architecture, known issues, exit codes`.

## Verification (executor, after Task 6)

- Unit suite PASS; `--help` exits 0; ruff as Task 6 Step 2.
- Gate 2 code review (review plan § Review gates).
- Live smoke run per `docs/validation/smoke-test-recipe.md`, after the user
  OKs the song: the summary prints, and `echo $?` prints 0 for a clean
  run.
- "Chrome still quits on Ctrl-C" rests on the unchanged `finally` block in
  `__main__` (checked by reading, Gate 2).
- Not testable live without forcing failures: exit 1 and Ctrl-C 130 rest on
  the unit tests; report them as NOT TESTED live.
