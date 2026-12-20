# Plan: Phase 2 approved deletions and archives

Parent: [`docs/plans/2026-12-19-REVIEW_PLAN.md`](2026-12-19-REVIEW_PLAN.md) § Phase 2.
Evidence: [`docs/investigations/2026-12-19-dead-code-inventory.md`](../investigations/2026-12-19-dead-code-inventory.md)
("inventory"). Approval: `docs/decisions.md` 2026-12-19 "Phase 2 dead-code
inventory outcome". Delete this plan when the PR lands.

## Goal and scope

Remove the code, CLI flags and tools the user approved for deletion, and
move the approved tools to `tools/archive/`. Runtime behaviour must not
change. **Out of scope:** `final_cleanup_pass` (Phase 3) and the
`packages/di/` refactor (Phase 4). The exception is the minimum DI edits
Tasks 4 and 5 need, named there.

One branch (`feature/phase2-deletions`), one PR. Commits: this plan
first, then one per task (`refactor: …`, with the task's doc edits and the
new unit-test count in the body), then a Finish commit for docs, and last a
commit deleting this plan.

## Conventions (apply to every task)

- **Where:** work in the worktree
  `/Users/victorbrilon/Code/kv-downloader/.claude/worktrees/dead-code-inventory`.
  It has no venv, so use the primary checkout's: `P=/Users/victorbrilon/Code/kv-downloader/bin`.
  `python -m pytest` run from the worktree root imports the worktree's
  `packages/`.
- **Line numbers** are as of `1ca40e4` and shift as you edit. Find each
  target by its content; the numbers only help you locate it.
- **Paths:** `config.py`, `config_manager.py`, `selectors.py` are in
  `packages/configuration/`; `login_manager.py` in
  `packages/authentication/`; `file_manager.py` in
  `packages/file_operations/`; `download_manager.py` in
  `packages/download_management/`; `click_handlers.py`,
  `error_handling.py` in `packages/utils/`; `adapters.py`,
  `interfaces.py`, `config_impl.py` in `packages/di/`; csv_converter files
  in `packages/csv_converter/`; `conftest.py` is `tests/conftest.py`;
  unqualified test files are in `tests/unit/`. Tools listed without a
  folder are in `tools/`.
- **Tests that touch removed code:** delete a test whose subject is the
  removed code. A test that also checks kept behaviour keeps that part,
  with the removed-code lines (calls, mock attributes, assertions) taken
  out. A test file left with no tests is deleted whole. Mocks and `spec`s
  that set up a removed method lose that setup.
- **Leftovers:** remove imports, variables and helpers that become unused
  (ruff `F401`/`F841` on touched files flags most), and docstrings and
  comments that describe removed code.
- **Unexpected live reference:** if a grep shows production code (in
  `packages/` or `karaoke_automator.py`) calling something this plan
  deletes, and the inventory doesn't list that caller, stop and report it.
  Don't delete it, and don't work around it.
- **Commands** (from the worktree root):
  - unit: `$P/python -m pytest tests/unit/ -q`. Baseline at `1ca40e4`:
    `514 passed, 12 deselected, 61 subtests passed` (deselected = tests
    marked `live`);
  - regression: `$P/python -m pytest tests/regression -q`. Baseline:
    `1 passed, 2 deselected`;
  - lint: `$P/ruff check <touched files>`;
  - every touched file outside the unit suite (`tests/integration/`,
    `tests/regression/`, top-level `tools/`):
    `$P/python -m py_compile <file>`. Integration tests are not run (they
    need the live site);
  - before Task 1, save `$P/ruff check . --statistics` output to the
    scratchpad as the lint baseline.

After **each** task: the unit and regression suites have zero failures,
and the counts drop only by the tests the task deleted. Also run
`grep -rnw <name> packages karaoke_automator.py tests tools --exclude-dir=archive`
for each removed function, method, constant, flag and parameter. It must
find no use of the removed thing. A same-named survivor is fine: the
`KaraokeVersionAutomator.load_songs_config` method is kept, and so is
`ConfigurationManager.load_songs_config`, which it calls.

## Task 1: baseline/A-B CLI modes

- `karaoke_automator.py`: delete the `--baseline-test`, `--ab-test` and
  `--list-baselines` `add_argument` calls and their three `if args.…:`
  dispatch blocks (currently lines 991-996 and 1011-1035).
- Delete `packages/utils/baseline_tester.py`, and its imports and `__all__`
  entries in `packages/utils/__init__.py` (the `from .baseline_tester
  import (...)` block: `BASELINE_CONFIGURATIONS`,
  `PerformanceBaselineTester`, `list_baselines`, `quick_regression_test`,
  `run_ab_test`).
- `docs/architecture.md`: remove the "A/B testing" bullet in the
  profiling section (lines 77-81) and the "A/B baseline tests" bullet
  (210-211). `README.md` doesn't mention these flags.
- PASS adds: `$P/python karaoke_automator.py --help` exits 0 and lists none
  of the three flags.

## Task 2: `--profile` and the profiler

- Delete every `@profile_timing(...)` decorator line and each file's
  `profile_timing` import. If an import line imports other names too, keep
  those. There are 28 lines in 8 files: `karaoke_automator.py` and
  `packages/{track_management/track_manager, configuration/config_manager,
  progress/progress_tracker, browser/chrome_manager,
  file_operations/file_manager, download_management/download_manager,
  authentication/login_manager}.py`. No test or tool uses the profiler.
- `karaoke_automator.py`: delete the `--profile` argument, the
  `if args.profile:` block, `self.profiler = get_profiler()` (line 66),
  the three `if self.profiler.enabled:` blocks in the final-report method
  (lines 933-938, 951-954, 966-972), and the `get_profiler`/
  `initialize_profiler` imports.
- Delete `packages/utils/performance_profiler.py` and its imports and
  `__all__` entries in `packages/utils/__init__.py`.
- `docs/architecture.md`: remove the whole "## Performance profiling"
  section, from its heading through the line before the next `---` rule,
  and the `logs/performance/*.log` table row (195). Leave dated historical
  docs (`docs/spikes/`, `docs/validation/2026-05-08-*`) alone.
- PASS adds: `--help` exits 0 without `--profile`;
  `grep -rnE "profile_timing|profile_selenium|get_profiler|initialize_profiler|performance_profiler|self\.profiler" packages karaoke_automator.py tests`
  prints nothing.

## Task 3: tools

- `git mv` to `tools/archive/` (keep file names; drop the `inspection/`
  level). From `tools/`: `diag_basket_http.py`, `diag_solo_only.py`,
  `probe_concurrent_processes.py`, `probe_concurrent_tabs.py`,
  `probe_direct_api.py`, `probe_direct_fetch.py`,
  `probe_network_capture.py`, `probe_dom_scrape.py`, `probe_dom_deep.py`,
  `probe_mixer_state.py`, `probe_script_source.py`; from
  `tools/inspection/`: `inspect_selectors.py`,
  `inspection/verify_solo_button_detection.py`. That is 13 files; the
  inventory's "11" miscounted the two `inspection/` rows. Don't edit them:
  their `parents[1]` root no longer points at the repo, and archived tools
  are kept for citation, not to run.
- `git rm` `tools/inspection/debug_track_discovery.py`,
  `inspect_key_controls.py`, `simple_page_test.py`. `tools/inspection/`
  is then empty and goes too.
- New `tools/archive/README.md`: one line per file saying what it showed
  and which doc cites it (inventory § 2), plus one sentence: "Kept as
  evidence for the docs that cite them; not maintained, and their import
  paths assume the old location."
- `pyproject.toml`: add `extend-exclude = ["tools/archive"]` under the
  existing `[tool.ruff]` table (it has only `line-length` today). It
  applies to `ruff check` and `ruff format`, so unmaintained code isn't
  linted.
- Rewrite `tools/README.md` to what exists: `audio_check.py`,
  `csv_to_songs.py`, `probe_track_mapping.py` (one line each), and a link to
  `archive/README.md`. Drop the 9-script inspection list and the
  `probe_script_source` login note (that note moves into the archive
  README line).
- Citations: run
  `grep -rn "<basename>" docs README.md CLAUDE.md tests packages tools --exclude-dir=archive`
  for each of the 16 files.
  - **Moved file:** change the cited path to `tools/archive/<name>`
    everywhere except `docs/handoff-*`, `docs/decisions.md`, the inventory
    doc and the parent plan. Those are records of their date, so leave
    them alone. Known hits:
    - `docs/plans/2026-05-08-tier2-parallel-downloads.md:10-16,42`
    - `docs/site-flow/2026-05-09-mixer-state-capture.md:114-120`
    - `docs/site-flow/trackslevels-format.md:38`
    - `docs/validation/smoke-test-recipe.md:135`
    - `packages/configuration/selectors.py:27` (a comment)
  - **Deleted file:** remove the list item or table row that names it, in
    `tests/README.md:14` and `tests/test_suite_readme.md:22,28,92`. If a
    whole section of those files is then empty or only lists files that
    don't exist, remove the section. Prose elsewhere that only mentions a
    deleted file in passing stays.
- Fix the two `F841` in kept `tools/probe_track_mapping.py:151,156`
  (Phase 1 step 3 leftovers): delete the assignment, keeping the right-hand
  side as a bare call if it has side effects.
- PASS adds: `$P/ruff check tools` is clean; `py_compile` on
  top-level `tools/*.py` (not the archive).

## Task 4: unreferenced functions and constants

Delete each, with its re-exports and the tests that test only it
(inventory § 3 lists every reference):
- `config.py`: `DELAY_BETWEEN_DOWNLOADS`, `MAX_RETRIES`, `LOGIN_URL`,
  `DOWNLOAD_TIMEOUT`, `SONGS_CONFIG_FILE`, `TRACK_INTERACTION_DELAY`,
  `SOLO_ACTIVATION_MAX_WAIT`, `FILE_CHECK_INTERVAL`, `SOLO_CHECK_INTERVAL`,
  `CLICK_HANDLER_DELAY`, `TRACK_SELECTION_MAX_RETRIES`,
  `SOLO_ACTIVATION_DELAY` (not `_SIMPLE`/`_COMPLEX`/`_SPECIAL`),
  `DOWNLOAD_MONITORING_INITIAL_WAIT`; `packages/configuration/__init__.py`
  re-exports; the test lines in `tests/unit/test_config.py` and
  `test_click_handlers.py:384,388`.
  - DI edit: `packages/di/config_impl.py:40,47` reads
    `SOLO_ACTIVATION_DELAY` into a `solo_activation_delay` field that only
    `tests/unit/test_dependency_injection.py:523-545` reads. Remove the
    field, its getter (and its `IConfig` interface method, if one exists),
    and those test lines.
  - `docs/architecture.md:37-38`: drop `CLICK_HANDLER_DELAY` and
    `TRACK_SELECTION_MAX_RETRIES` from the example lists; keep the
    sentence.
- `selectors.py`: `LOGIN_STATUS_SELECTORS`.
- `login_manager.py`: `load_session` and the 7 private helpers reached
  only through it (`_load_and_validate_session_data`,
  `_restore_browser_state`, `_restore_cookies`, `_restore_cookie_fallback`,
  `_restore_local_storage`, `_restore_session_storage`,
  `_verify_session_restoration`), and `is_session_valid`. Before deleting
  each helper, grep it again: delete it only if no surviving method calls
  it. Tests: `test_authentication.py`, `test_session_persistence.py`, and
  the `conftest.py:373` fixture line.
- `config_manager.py`: module-level `load_songs_config`,
  `validate_configuration`, `get_configuration_summary` and
  `_default_config_manager`; methods `validate_configuration_file`,
  `get_configuration_summary`; the `load_songs_config` re-export in
  `configuration/__init__.py:14`. `karaoke_automator.py`: the
  `validate_configuration` and `get_configuration_summary` wrapper methods
  (keep its `load_songs_config` method: it is live). Tests: the tests
  calling these in `tests/regression/test_config_refactor.py`, and
  `tests/regression/test_regression_suite.py:132`.
- `download_manager.py`: `_handle_download_popup`.
- `file_manager.py`: `check_for_completed_downloads` and
  `cleanup_existing_downloads`, plus any private helper they alone call
  (grep each). DI edit: `FileManagerAdapter.check_for_completed_downloads`
  (`adapters.py:85-88`) and the `IFileManager` method
  (`interfaces.py:41`). Tests: `test_completion_debug.py`,
  `test_stuck_processing_regression.py`,
  `test_download_detection_regression.py`, `test_dependency_injection.py`,
  `test_download_cleanup.py`, `test_song_folders.py` (the
  `cleanup_existing_downloads` test around line 215-252),
  `test_unit_comprehensive.py:138-181`. Delete only the tests that exercise
  the removed methods; keep the others in those files.
- `click_handlers.py`: `safe_click_with_scroll` and its `utils/__init__.py`
  re-export; its tests in `test_click_handlers.py`.
- `error_handling.py`: `file_operation_safe`, `retry_on_failure`, their
  re-exports and tests (`test_error_handling.py`); `docs/architecture.md:63-64`.
- csv_converter: `ArtistNormalizer.get_search_variants`,
  `MatchScorer.is_acceptable`, `MatchScorer.is_high_confidence`,
  `YAMLWriter.from_match_results` (no tests).

## Task 5: `clear_song_folder` and the clear flags

- `file_manager.py`: delete `clear_song_folder`; remove `setup_song_folder`'s
  `clear_existing` parameter and its `if clear_existing:` branch.
- `download_manager.py`: remove `download_current_mix`'s
  `cleanup_existing` parameter and the argument it forwards to
  `setup_song_folder` (line 110).
- Callers: drop `clear_existing=False` (`karaoke_automator.py:383`) and
  `cleanup_existing=False` (`:621`, `:782`).
- DI edit: `IFileManager.setup_song_folder` and
  `FileManagerAdapter.setup_song_folder` (`interfaces.py:23`,
  `adapters.py:29-30`) lose the parameter.
- Tests: remove the argument from calls in
  `test_dependency_injection.py:473,734`, `test_automation_workflow.py:311`,
  `test_song_folders.py:153,189`, `tests/integration/test_download_fix.py:89`
  and `tests/integration/test_end_to_end_comprehensive.py:178`. Delete
  tests whose purpose was the clear behaviour, e.g. the
  `clear_song_folder`-not-called assertions in
  `test_automation_workflow.py:237,252`, and any `test_song_folders.py`
  test that checks `cleanup_existing=True` clears the folder.
- Why it is safe: every production call passes `False` today, so removing
  the `True` path changes nothing at run time.

## Finish

1. Full unit and regression suites, `ruff check` on every touched file,
   `py_compile` on touched files outside the unit suite, and `--help`
   exits 0.
2. `$P/ruff check . --statistics` against the saved baseline: no new rule
   codes, and no code's count rises. The `E722` and `F841` counts fall
   (the profiler's bare `except`, the deleted tools' items and the
   `probe_track_mapping` fixes).
3. Docs commit: run the doc-drift skill (`~/.claude/skills/doc-drift/SKILL.md`)
   on the claims about the removed code, and update the CLAUDE.md test
   count ("514 tests as of 2026-12-19") to the new number and date.
4. Gate 2 code review: `superpowers:requesting-code-review` with the
   reviewer on `model: "fable"`. Fix Critical and Important findings, or
   reject one with evidence; one re-review. It must pass before merge.
5. Live smoke run after gate 2. It needs its own OK from the user naming
   the song; the approval of this plan doesn't cover it. Follow
   `docs/validation/smoke-test-recipe.md` with `PYTHONPATH` = the worktree
   and `SMOKE_DOWNLOAD_FOLDER` = a scratch folder. PASS: every track
   completes, and the recipe's § "Audio check" (`tools/audio_check.py
   match`) against the user's finished folder for that song reports a
   one-to-one mapping. The recipe bypasses `__main__`; `--help` covers the
   argparse edit. If a later fix touches runtime code, smoke again.
6. Delete this plan (last commit), merge per the global completion
   procedure, then in a docs PR update the parent plan's STATUS line
   (Phase 2 done, next Phase 3) and `HANDOFF.md`.
