# Plan: Phase 2 approved deletions and archives

Parent: [`docs/plans/2026-12-19-REVIEW_PLAN.md`](2026-12-19-REVIEW_PLAN.md) § Phase 2.
Evidence: [`docs/investigations/2026-12-19-dead-code-inventory.md`](../investigations/2026-12-19-dead-code-inventory.md)
("inventory"). Approval: `docs/decisions.md` 2026-12-19 "Phase 2 dead-code
inventory outcome". Delete this plan when the PR lands.

## Goal and scope

Remove the code, CLI flags and tools the user approved for deletion, and
move the approved tools to `tools/archive/`. Runtime behaviour must not
change. **Out of scope:**
- `final_cleanup_pass` (Phase 3);
- the `packages/di/` refactor (Phase 4), except the minimum DI edits that
  Tasks 4 and 5 name;
- anything the inventory didn't approve, even when this PR leaves it
  newly unused. Those items are listed under "Knock-on items" and go to
  `docs/known-issues.md`.

One branch (`feature/phase2-deletions`), one PR. Commits, in order:
1. this plan;
2. one commit per task (`refactor: …`), carrying that task's doc edits,
   its doc-drift check, and a body listing the new test counts and each
   removed test id with a one-line reason;
3. a Finish docs commit;
4. a last commit that deletes this plan.

## Conventions (apply to every task)

- **Where:** work in the worktree
  `/Users/victorbrilon/Code/kv-downloader/.claude/worktrees/dead-code-inventory`.
  It has no venv, so use the primary checkout's:
  `P=/Users/victorbrilon/Code/kv-downloader/bin`. `python -m pytest` run
  from the worktree root imports the worktree's `packages/`.
- **Line numbers** are as of `1ca40e4` and shift as you edit. Find each
  target by its content; the numbers only help you locate it.
- **Paths:**
  - `packages/configuration/`: `config.py`, `config_manager.py`, `selectors.py`.
  - `packages/authentication/`: `login_manager.py`.
  - `packages/file_operations/`: `file_manager.py`.
  - `packages/download_management/`: `download_manager.py`.
  - `packages/utils/`: `click_handlers.py`, `error_handling.py`.
  - `packages/di/`: `adapters.py`, `interfaces.py`, `config_impl.py`.
  - `packages/csv_converter/`: the csv_converter files.
  - `tests/conftest.py` is `conftest.py`. Unqualified test files are in
    `tests/unit/`, and tools without a folder are in `tools/`.
- **Tests that touch removed code:**
  - Delete a test whose subject is the removed code.
  - A test that also checks kept behaviour stays. Take out only the lines
    about removed code: calls, `@patch` decorators and their mock
    parameters, mock setup, assertions.
  - Delete a test file only when it has no tests left.
  - The dispositions in the tasks below override this rule where they
    differ.
- **Leftovers:** remove imports, variables and private helpers that
  become unused, and docstrings and comments that describe removed code.
  `ruff` `F401`/`F841` on the touched files flags most of them. The
  exception is anything listed under "Knock-on items": keep those.
- **Unexpected live reference:** stop and report if a grep shows
  production code (`packages/` or `karaoke_automator.py`) calling
  something this plan deletes, from a caller the inventory doesn't list.
  Don't delete it and don't work around it.
- **Commands** (from the worktree root):
  - unit tests: `$P/python -m pytest tests/unit/ -q`. Baseline at
    `1ca40e4`: `514 passed, 12 deselected, 61 subtests passed`.
    Deselected tests are marked `live`.
  - regression tests: `$P/python -m pytest tests/regression -q`.
    Baseline: `1 passed, 2 deselected`.
  - lint: `$P/ruff check <touched files>`.
  - every touched file outside the unit suite (`tests/integration/`,
    `tests/regression/`, top-level `tools/`):
    `$P/python -m py_compile <file>`. Integration tests are not run: they
    need the live site.
- **Before Task 1,** save these to the scratchpad as baselines:
  - `$P/ruff check . --statistics`;
  - `$P/python -m pytest tests/unit tests/regression --collect-only -q -m ""`
    (every test id, live ones included).

**Gate after each task:**
1. The unit and regression suites have zero failures, and the regression
   suite still has at least 1 passed.
2. Re-collect the test ids and diff them against the previous list. Every
   removed id is listed in the commit body with its reason. No other id
   disappears.
3. For each removed function, method, constant and parameter, run
   `grep -rnw <name> packages karaoke_automator.py tests tools --exclude-dir=archive`.
   It must find no use of the removed thing. A same-named survivor is
   fine: `KaraokeVersionAutomator.load_songs_config` and
   `ConfigurationManager.load_songs_config` stay.
4. For removed CLI flags, run `grep -rn -e '--<flag>' …` and the `args.`
   grep given in Task 1 or 2.

## Task 1: baseline/A-B CLI modes

- `karaoke_automator.py`: delete the `--baseline-test`, `--ab-test` and
  `--list-baselines` `add_argument` calls (991-996) and their three
  `if args.…:` dispatch blocks (1011-1035).
- Delete `packages/utils/baseline_tester.py`. In
  `packages/utils/__init__.py`, delete its whole `from .baseline_tester
  import (...)` block (`BASELINE_CONFIGURATIONS`,
  `PerformanceBaselineTester`, `list_baselines`, `quick_regression_test`,
  `run_ab_test`) and the matching `__all__` entries.
- `docs/architecture.md`: delete the "A/B testing" bullet (77-81) and the
  "A/B baseline tests" bullet (210-211). `README.md` doesn't mention these
  flags.
- PASS adds:
  - `$P/python karaoke_automator.py --help` exits 0 and lists none of the
    three flags;
  - `grep -nE "args\.(baseline_test|ab_test|list_baselines)" karaoke_automator.py`
    prints nothing.

## Task 2: `--profile` and the profiler

- Delete every `@profile_timing(...)` decorator line and each file's
  `profile_timing` import, keeping any other names an import line
  imports. Count it with
  `grep -rnE "^\s*@profile_timing" --include=*.py packages karaoke_automator.py`:
  27 lines in 8 files. The inventory's "28×" is a typo; its own per-file
  numbers sum to 27. The files are `karaoke_automator.py` (7),
  `track_management/track_manager.py` (5),
  `download_management/download_manager.py` (6),
  `file_operations/file_manager.py` (4), `browser/chrome_manager.py` (2),
  and 1 each in `authentication/login_manager.py`,
  `configuration/config_manager.py` and `progress/progress_tracker.py`.
  No test or tool uses the profiler.
- `karaoke_automator.py`:
  - delete the `--profile` argument and the `if args.profile:` block;
  - delete `self.profiler = get_profiler()` (66) and the three
    `if self.profiler.enabled:` blocks in the final-report method
    (933-938, 951-954, 966-972);
  - delete the `get_profiler`/`initialize_profiler` imports;
  - reword the `--max-tracks` log text "for faster profiling" (≈320).
- Delete `packages/utils/performance_profiler.py`, and its import block
  and `__all__` entries in `packages/utils/__init__.py`.
- `docs/architecture.md`:
  - delete the whole "## Performance profiling" section, from its heading
    through the `---` rule that follows it (69-85), so only one rule
    remains. Its last sentence ("see `docs/baselines/`", 83) goes too,
    on purpose: line 9 already points there;
  - delete the `logs/performance/*.log` table row (195);
  - change line 28 (`utils/ # Logging, error handling, performance
    profiling`) to drop "performance profiling".
  - Leave dated historical docs alone (`docs/spikes/`,
    `docs/validation/2026-05-08-*`).
- PASS adds:
  - `--help` exits 0 without `--profile`;
  - `grep -nE "args\.profile" karaoke_automator.py` prints nothing;
  - `grep -rnE "profile_timing|profile_selenium|get_profiler|initialize_profiler|performance_profiler|PerformanceProfiler|self\.profiler" packages karaoke_automator.py tests`
    prints nothing.

## Task 3: tools

- **Archive (13 files):** `git mv` each to `tools/archive/`, keeping the
  file name and dropping the `inspection/` level. Don't edit them: their
  `parents[1]` root no longer points at the repo, and archived tools are
  kept for citation, not to run.
  - From `tools/`: `diag_basket_http.py`, `diag_solo_only.py`,
    `probe_concurrent_processes.py`, `probe_concurrent_tabs.py`,
    `probe_direct_api.py`, `probe_direct_fetch.py`,
    `probe_network_capture.py`, `probe_dom_scrape.py`,
    `probe_dom_deep.py`, `probe_mixer_state.py`,
    `probe_script_source.py`.
  - From `tools/inspection/`: `inspect_selectors.py`,
    `verify_solo_button_detection.py`.
- **Delete:** `git rm` `tools/inspection/debug_track_discovery.py`,
  `inspect_key_controls.py` and `simple_page_test.py`. `tools/inspection/`
  is then empty and goes too.
- **New `tools/archive/README.md`:**
  - one line per file: what it showed and which doc cites it (inventory
    § 2);
  - the `probe_script_source` login note, moved from `tools/README.md`;
  - the sentence: "Kept as evidence for the docs that cite them; not
    maintained, not linted, and their import paths assume the old
    location."
- **`pyproject.toml`:** add `extend-exclude = ["tools/archive"]` under the
  existing `[tool.ruff]` table, which today has only `line-length`. This
  follows decision 2026-12-19 #3: archived code is kept as evidence, so
  its lint items, such as the `F841` in `probe_direct_api.py`, are not
  fixed.
- **Rewrite `tools/README.md`** to list what exists: `audio_check.py`,
  `csv_to_songs.py` and `probe_track_mapping.py` (one line each), and a
  link to `archive/README.md`. Drop the 9-script inspection list.
- **Citations:** for each of the 16 files, run
  `grep -rn "<basename>" docs README.md CLAUDE.md tests packages tools --exclude-dir=archive`.
  - **Moved file:** change the cited path to `tools/archive/<name>`
    everywhere except `docs/handoff-*`, `docs/decisions.md`, the inventory
    doc and the parent plan. Those record their own date, so leave them.
    Known hits:
    - `docs/plans/2026-05-08-tier2-parallel-downloads.md:8`: the "probe
      scripts in `tools/`" lead-in line; the names on 10-16 are bare;
      also check line 42;
    - `docs/site-flow/2026-05-09-mixer-state-capture.md:114-120`;
    - `docs/site-flow/trackslevels-format.md:38`;
    - `docs/validation/smoke-test-recipe.md:135`: also change "(see
      `tools/README.md`)" to "(see `tools/archive/README.md`)";
    - `packages/configuration/selectors.py:27`: a comment.
  - **Deleted file:** remove the list item or table row that names it, in
    `tests/README.md:14` and `tests/test_suite_readme.md:20,22,28,88,92,145`.
    If a section of those files is then empty, or lists only files that
    don't exist, remove the section. Elsewhere, prose that mentions a
    deleted file in passing stays.
- **Fix the two `F841` in the kept `tools/probe_track_mapping.py:151,156`**
  (Phase 1 step 3 leftovers). Delete the assignment. If the right-hand
  side has side effects (it calls the driver or the network), keep it as
  a bare call.
- PASS adds:
  - `$P/ruff check tools --select E722,F841` prints nothing;
  - `$P/ruff check tools` shows only the six existing `E402` in
    `probe_track_mapping.py`. They stay (parent plan Phase 1 step 5);
  - `py_compile` passes on the top-level `tools/*.py`.

## Task 4: unreferenced functions and constants

Delete each item below, with its re-exports. Inventory § 3 lists every
reference.

- **`config.py` constants:** `DELAY_BETWEEN_DOWNLOADS`, `MAX_RETRIES`,
  `LOGIN_URL`, `DOWNLOAD_TIMEOUT`, `SONGS_CONFIG_FILE`,
  `TRACK_INTERACTION_DELAY`, `SOLO_ACTIVATION_MAX_WAIT`,
  `FILE_CHECK_INTERVAL`, `SOLO_CHECK_INTERVAL`, `CLICK_HANDLER_DELAY`,
  `TRACK_SELECTION_MAX_RETRIES`, `SOLO_ACTIVATION_DELAY` (keep
  `_SIMPLE`, `_COMPLEX` and `_SPECIAL`), `DOWNLOAD_MONITORING_INITIAL_WAIT`.
  - Also delete their `packages/configuration/__init__.py` re-exports and
    the lines that test them in `tests/unit/test_config.py` and
    `test_click_handlers.py:384,388`.
  - Minimal DI edit: `config_impl.py:40,47` stops importing and passing
    `SOLO_ACTIVATION_DELAY`, so `Config` uses its existing default
    (`solo_activation_delay: float = 2.0`). Keep the field, the getter
    and `IConfig.get_solo_activation_delay`; Phase 4 owns DI. In
    `test_dependency_injection.py`, drop the `@patch` of the constant
    (≈523) and change the 5.0 assertion (≈531) to the 2.0 default. The
    explicit 3.0 case (≈539-545) stays.
  - `docs/architecture.md:37-38`: drop `CLICK_HANDLER_DELAY` and
    `TRACK_SELECTION_MAX_RETRIES` from the example lists, and keep the
    sentence.
- **`selectors.py`:** `LOGIN_STATUS_SELECTORS`.
- **`login_manager.py`:**
  - Delete `load_session`, the 7 private helpers reached only through it
    (`_load_and_validate_session_data`, `_restore_browser_state`,
    `_restore_cookies`, `_restore_cookie_fallback`,
    `_restore_local_storage`, `_restore_session_storage`,
    `_verify_session_restoration`), and `is_session_valid`. Grep each
    helper before deleting it, and delete it only if no surviving method
    calls it.
  - Remove the now-unused `SESSION_MAX_AGE_SECONDS` import, and keep the
    constant (see Knock-on items).
  - Test dispositions:
    - `test_authentication.py:280-330`: these four tests cover the live
      `login()`. Keep them and drop only their
      `@patch.object(LoginManager, 'load_session')` decorator and its mock
      parameter.
    - Delete the tests elsewhere in `test_authentication.py` and
      `test_session_persistence.py` whose subject is `load_session` or
      `is_session_valid`. That includes
      `test_session_persistence.py::test_session_persistence_logic`: it
      checks the save→valid→expired round trip, which no longer exists,
      so `save_session` (a knock-on item) loses its test along with it.
    - `test_authentication.py::test_complete_login_logout_cycle`
      (≈561-565): remove the
      `with patch.object(self.manager, 'load_session', …):` wrapper and
      dedent its body.
    - `conftest.py:373`: drop the `load_session` mock attribute.
- **`config_manager.py` and `karaoke_automator.py`:**
  - In `config_manager.py`, delete the module-level `load_songs_config`,
    `validate_configuration`, `get_configuration_summary` and
    `_default_config_manager`, and the methods
    `validate_configuration_file` and `get_configuration_summary`.
  - Delete the `load_songs_config` re-export in
    `configuration/__init__.py:14`.
  - In `karaoke_automator.py`, delete the `validate_configuration` and
    `get_configuration_summary` wrapper methods (168-174). Keep its
    `load_songs_config` method.
  - Test dispositions:
    - `tests/regression/test_regression_suite.py:132-133`: replace with
      `from packages.configuration import ConfigurationManager` and
      `songs = ConfigurationManager().load_songs_config()`. This is the
      suite's only non-live test, so it must still pass.
    - `tests/regression/test_config_refactor.py`: keep the file
      (`tests/run_tests.py:32` names it). Drop `load_songs_config` from
      the `:16` import, and remove the parts that test the removed code
      (≈36-64, 87-91). Keep the kept-behaviour parts (≈28-31, 80-84).
      `py_compile` it.
- **`download_manager.py`:** `_handle_download_popup`. This also removes
  2 of the file's 5 `E722`.
- **`file_manager.py`:**
  - Delete `check_for_completed_downloads` and
    `cleanup_existing_downloads`. No private helper is used only by them;
    all have other callers.
  - Minimal DI edit: delete
    `FileManagerAdapter.check_for_completed_downloads`
    (`adapters.py:85-88`) and the `IFileManager` method
    (`interfaces.py:41`). Callers of the adapter method exist only in
    tests.
  - Test dispositions:
    - `test_stuck_processing_regression.py::test_completion_monitoring_timeout_detection`
      (≈61-102): it tests live `_find_new_completed_files`. Drop only
      the `check_for_completed_downloads` call and its assertion
      (≈99-102).
    - Delete `test_stuck_processing_regression.py::test_fix_should_process_existing_files`
      (≈162-185): its whole body depends on the removed method's result.
    - `test_download_detection_regression.py::test_file_processing_pipeline`:
      this tests `wait_for_download_to_start` and
      `clean_downloaded_filename`. Drop the "Step 3" comment, call and
      assertion (≈122-124); nothing later uses `completed_files`. Also
      drop the `'check_for_completed_downloads'` entry in the
      method-name list (≈141).
    - Delete only these tests, whose subject is a removed method:
      - `test_completion_debug.py::test_completion_detection` (17). The
        four `test_monitor_progress_*` tests in that file stay.
      - `test_download_cleanup.py::test_download_cleanup` (33) and
        `::test_cleanup_patterns` (100).
        `test_wait_for_download_readiness_uses_modal_text_not_page_source`
        (167) stays.
      - The `test_song_folders.py` test around 211-252. It is marked
        `live`, so the deselected count drops.
      - `test_unit_comprehensive.py:138-181`.
      Trim each file's `__main__` runner of the deleted names.
    - `test_dependency_injection.py`: remove the
      `check_for_completed_downloads` stub method (≈485) inside the kept
      `test_file_manager_interface_abstract_methods`. No test there is
      deleted.
- **`click_handlers.py`:** `safe_click_with_scroll`, its
  `utils/__init__.py` re-export and its tests in `test_click_handlers.py`.
  Its now-unused imports go; `WEBDRIVER_BRIEF_TIMEOUT` itself stays (it
  is used in `track_manager.py`).
- **`error_handling.py`:** `file_operation_safe` and `retry_on_failure`,
  their re-exports and their tests in `test_error_handling.py`; also
  `docs/architecture.md:63-64`.
- **csv_converter:** `ArtistNormalizer.get_search_variants`,
  `MatchScorer.is_acceptable`, `MatchScorer.is_high_confidence` and
  `YAMLWriter.from_match_results`. They have no tests.
- **Session docs:** these describe `load_session` restoring a pickle with
  a 24-hour expiry, which never ran in production.
  - `README.md` § "Session Persistence" (≈204-222, the intro sentence at
    ≈205 and the bullets at ≈207-210 included): rewrite it in one
    pass so it says the login persists through Chrome's profile in
    `chrome_profile/`. It may still say `.cache/session_data.pkl` is
    written, because `save_session` is kept, but not that it is read or
    expires.
  - `docs/architecture.md:183`: delete the "Session cache … 24-hour
    expiry" bullet.

## Task 5: `clear_song_folder` and the clear flags

- **`file_manager.py`:** delete `clear_song_folder`, then its `shutil`
  import if that is now unused. Remove `setup_song_folder`'s
  `clear_existing` parameter, its `if clear_existing:` branch and its
  docstring line (≈185).
- **`download_manager.py`:**
  - `download_current_mix` (221): remove the `cleanup_existing`
    parameter, its docstring line (≈227), and the argument it passes at
    237.
  - `_setup_file_management` (99): remove its `cleanup_existing`
    parameter, its docstring line (104), and the `clear_existing=…`
    argument at 110.
  - `cleanup_existing` is the third positional parameter of
    `download_current_mix`. Verify with
    `grep -rn -A7 "download_current_mix(" packages karaoke_automator.py tests tools --exclude-dir=archive`
    that no call passes more than 2 positional arguments. Today none
    does.
- **Callers:** drop `clear_existing=False` (`karaoke_automator.py:383`)
  and `cleanup_existing=False` (621, 782).
- **Minimal DI edit:** `IFileManager.setup_song_folder` and
  `FileManagerAdapter.setup_song_folder` (`interfaces.py:23`,
  `adapters.py:29-30`) lose the parameter.
- **Tests:** no test is deleted in this task; only arguments and
  assertions change.
  - `test_dependency_injection.py:356,358`: change to
    `adapter.setup_song_folder("test_song")` and
    `assert_called_once_with("test_song")`.
  - `test_dependency_injection.py:473`: drop the parameter from the stub.
  - `test_dependency_injection.py:734-735`: change to
    `setup_song_folder('Song Folder')` and
    `assert_called_once_with('Song Folder')`.
  - Drop the argument at `test_automation_workflow.py:311`,
    `test_song_folders.py:153,189`,
    `tests/integration/test_download_fix.py:89` and
    `tests/integration/test_end_to_end_comprehensive.py:178`.
  - `test_automation_workflow.py:237,252`: remove only the two
    `clear_song_folder`-not-called assertion lines. The tests themselves
    assert `cleanup_partial_downloads`, which is kept behaviour.
- **New test (TDD style, written first):** the chain
  `download_current_mix` → `_setup_file_management` →
  `FileManagerAdapter.setup_song_folder` → `FileManager.setup_song_folder`
  runs only on the browser path, and current tests mock it. Add one
  `tmp_path` unit test:
  - build a `DownloadManager` with `FileManagerAdapter(FileManager())`,
    with `DOWNLOAD_FOLDER`/`_download_folder` pointed at `tmp_path`;
  - put an `.mp3` in the song folder;
  - call `_setup_file_management(song_folder)`;
  - assert it returns the song path and the `.mp3` survives.
  It fails until the signatures change, then passes. It also replaces the
  "no wipe" guard that the removed assertions gave.
- Why this is safe: every production call passes `False` today, so
  removing the `True` path changes nothing at run time.

## Knock-on items (keep; record in `docs/known-issues.md` in the Finish commit)

- `SESSION_MAX_AGE_SECONDS` (`config.py:72`): unreferenced after Task 4.
- `save_session` (`login_manager.py:366`, called at 360 and 653): it
  writes `.cache/session_data.pkl`, which nothing reads after Task 4 and
  nothing read in production before. `--clear-session` clears that file.
  Candidates for the next deletion ⏸ (Phase 3 or 6).
- `download_manager.py` now has 3 bare `except:`, not 5. Note this for
  the Phase 3 concern-4 brief.

## Finish

1. **Offline checks:**
   - full unit and regression suites;
   - `ruff check` and `py_compile` on every touched file;
   - `--help` exits 0;
   - the `__main__` path past `parse_args`: from an **empty scratch
     directory as cwd** (never the primary checkout, where it would
     delete the real `.cache/session_data.pkl`), run
     `$P/python <worktree>/karaoke_automator.py --clear-session`. It must
     exit 0.
2. **Lint:** compare `$P/ruff check . --statistics` with the saved
   baseline. No new rule code, and no code's count rises. Expected
   changes, from
   `$P/ruff check . --select E722,F841 --output-format concise` at
   `1ca40e4`:
   - `E722` goes from 8 to 3, all in `download_manager.py`. The ones that
     go: the profiler's 1, the 2 in the deleted inspection tools, and 2
     in `_handle_download_popup`.
   - `F841` goes from 4 to 1, the `download_manager.py` `track_match`.
     The ones that go: the 2 fixed in `probe_track_mapping.py` and 1 in
     the excluded archive.
   - Explain any other difference.
3. **Docs commit:**
   - update the CLAUDE.md test count ("514 tests as of 2026-12-19") to
     the new number;
   - add the Knock-on items to `docs/known-issues.md`;
   - add a superseding `docs/decisions.md` entry: decision "Phase 2
     dead-code inventory outcome" #3 said "archive 11", but the inventory
     § 2 table it approves lists 13 files, and 13 were archived.
4. **Gate 2 code review:** `superpowers:requesting-code-review` with the
   reviewer on `model: "fable"`. Fix Critical and Important findings, or
   reject one with evidence, then one re-review. It must pass before
   merge.
5. **Live smoke run** after gate 2. It needs its own OK from the user
   naming the song; approval of this plan doesn't cover it.
   - Follow `docs/validation/smoke-test-recipe.md` with `PYTHONPATH` set
     to the worktree and `SMOKE_DOWNLOAD_FOLDER` set to a scratch folder.
     Propose two runs of the same song in the one OK: the default run,
     and a `SMOKE_BROWSER_ONLY=1` run into a second scratch folder. The
     browser run exercises Task 5's re-signatured legacy chain.
   - **PASS** is the recipe's three Pass bullets: N/N, the folder check at
     least 60 s after the run, and the audio check, where every row is
     `OK` or `AMBIGUOUS`.
   - A `LOW` row with no `WRONG` row: report it to the user for a check
     by ear, and don't self-certify. The recipe says the `LOW` floor is
     provisional.
   - Record the first live run of the branch and scratch-folder modes in
     the recipe, as its note at 73-74 asks. If a later fix touches runtime
     code, smoke again.
6. **Merge:** delete this plan in the last commit, then merge per the
   global completion procedure. Afterwards, in a docs PR, update the
   parent plan's STATUS line (Phase 2 done, next Phase 3) and
   `HANDOFF.md`.
