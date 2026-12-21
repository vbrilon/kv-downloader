# Dead-code and feature inventory (review plan Phase 2)

Evidence table for the 2026-12-19 review plan (deleted; `docs/decisions.md`, "2026-12-20: codebase review complete")
§ Phase 2. Routed from the CLAUDE.md doc index. Built read-only at `623a731`.
**Nothing here is deleted until the user approves it**; their decisions go
in [`docs/decisions.md`](../decisions.md).

Recommendations: **keep**, **archive** (to `tools/archive/`, decision
2026-12-19 #3), **delete**, or **Phase 3/4** (a correctness or design
question, handed on rather than decided here).

## 1. CLI modes and the profiler

User's answer (2026-12-19): no mode was selected when asked which of
`--profile`, `--baseline-test`, `--ab-test`, `--list-baselines` they still
use. Read as "none"; to be confirmed at the ⏸.

Grep: `grep -rn "profile_timing\|get_profiler\|performance_profiler\|baseline_tester\|PerformanceBaselineTester\|ab_test\|list_baselines\|baseline_test\|\-\-profile" --include=*.py --include=*.md --include=*.toml --include=*.yaml .`

| Item | References | Docs | Rec. |
|---|---|---|---|
| `--baseline-test`, `--ab-test`, `--list-baselines` + `packages/utils/baseline_tester.py` (507 lines) | `karaoke_automator.py:991-1035` (argparse + dispatch), `packages/utils/__init__.py:3-8,43-46` (re-export). No tests. | `docs/architecture.md:77-81,210`; `docs/spikes/2026-05-08-phase-8-research.md:46` (historical) | **delete** |
| `--profile` + `packages/utils/performance_profiler.py` (485 lines) + `@profile_timing` | Decorator applied 28× in 8 files: `karaoke_automator.py` (7), `track_manager.py` (5), `download_manager.py` (6), `file_manager.py` (4), `chrome_manager.py` (2), `login_manager.py`, `config_manager.py`, `progress_tracker.py` (1 each). `self.profiler` report calls at `karaoke_automator.py:66,933-967`; `initialize_profiler` at `:1008`. No tests. | `docs/architecture.md:69-75,195`; `docs/validation/2026-05-08-click-track-timeout-fix.md` and the phase-8 spike (historical runs) | **delete** |

Why delete the baseline/A-B modes, beyond non-use:
- **They can't vary anything.** `_apply_baseline_configuration`
  (`baseline_tester.py:140-168`) does `setattr` on the `config` module at
  run time, but every consumer bound the values at import with
  `from ...config import X` (`track_manager.py:18-19`,
  `download_manager.py:20-21`, `chrome_manager.py:14`,
  `karaoke_automator.py:18`). Both arms of an A/B test run the same
  config.
- Its "current" baseline (solo delays 12/15/21 s) no longer matches
  `config.py:24-26` (5/7/10 s), and it tunes only legacy-path waits.
- `docs/baselines/2026-05-09-direct-api-baseline.md` was **not** produced by
  it: its "How to reproduce" is a plain `bin/python karaoke_automator.py`.
  `logs/performance/baselines/` (its output dir) does not exist in the
  primary checkout.

Why delete `--profile`: last output in `logs/performance/` is dated
2026-05-08; Phase 5 measures from `automation.log` lines, not the profiler.
Removing the decorators is not a behaviour change (they call through when
off, `performance_profiler.py:98-100`), but it touches 8 files and the
`__main__` path, so PASS needs `--help` exiting 0 and a live smoke run
(plan § Phase 2). The profiler's bare `except` (`:339`) goes with it.

## 2. `tools/`

Grep per file: `grep -rn "<basename>" --include='*.py' --include='*.md' --include='*.toml' --include='*.yaml' .`
Every tool's `packages/` imports still resolve (static AST check). Every
file's last commit is the 2026-12-19 ruff sweep (`9d39fdd`), which says
nothing about use. The exceptions are `audio_check.py` (#24) and
`verify_solo_button_detection.py` (2026-05-08).

| File | Purpose | Cited by | Rec. |
|---|---|---|---|
| `audio_check.py` | Verify tracks hold the right audio | tests, `tools/README.md`, smoke recipe | **keep** |
| `csv_to_songs.py` | CSV → site search → `songs.yaml` | `README.md:55-64` | **keep** (fixes in § 6) |
| `probe_track_mapping.py` | Report the server's track for each trackslevels position | `direct-api-mapping-precount-cascade.md:55,195` (playbook), `trackslevels-format.md:152` | **keep**, add to `tools/README.md` |
| `diag_basket_http.py`, `diag_solo_only.py`, `probe_concurrent_processes.py`, `probe_concurrent_tabs.py`, `probe_direct_api.py`, `probe_direct_fetch.py`, `probe_network_capture.py` | Tier-2 parallelism probes | `docs/plans/2026-05-08-tier2-parallel-downloads.md:10-16,42` (postmortem); `probe_direct_api` also `trackslevels-format.md:38` | **archive** (plan rule) |
| `probe_dom_scrape.py`, `probe_dom_deep.py`, `probe_mixer_state.py` | Mixer-state capture research (Q1) | `docs/site-flow/2026-05-09-mixer-state-capture.md:114-118` | **archive** |
| `probe_script_source.py` | Dump the inline mixer-init script | same doc `:120`, `smoke-test-recipe.md:135`, `tools/README.md:39` (login broken) | **archive** (below) |
| `inspection/inspect_selectors.py` | Is the `.track` selector UA-gated? | code comment `packages/configuration/selectors.py:27` | **archive** |
| `inspection/verify_solo_button_detection.py` | Live check of the solo-active detection fix | none | **archive** (one-off; legacy path still solos, so keep is also reasonable) |
| `inspection/debug_track_discovery.py` | Dump track elements per song | none | **delete**: unreferenced; its `sys.path` line adds `tools/`, not the repo root (`:21`), so it can't import |
| `inspection/inspect_key_controls.py` | Exploratory search for key controls | `tools/README.md:16`, `tests/test_suite_readme.md:22,92` | **delete**: superseded by `TrackManager.adjust_key`; no `sys.path` setup |
| `inspection/simple_page_test.py` | Page structure without login | `tools/README.md:21`, `tests/README.md:14`, `tests/test_suite_readme.md:28` | **delete**: trivial; same `sys.path` bug (`:15`) |

`probe_script_source.py`: it calls the same
`LoginManager.login_with_session_persistence()` as the automator. The
likely causes are a cwd-relative `chrome_profile/` and session cache
(`chrome_manager.py:89`, `login_manager.py:31`), plus a race in
`_submit_form`'s wait (`login_manager.py:286-300`: a "Log in" link already
on the page satisfies it before the redirect). These are hypotheses, NOT
TESTED. The smoke recipe already does its job by logging in through the
automator (`smoke-test-recipe.md:134-139`), so archive rather than fix.
The `_submit_form` race is a Phase 3 lead, though login is out of
correctness scope.

## 3. Unreferenced functions and constants

Sweep: every top-level function, method and UPPER_CASE constant in
`packages/` (except `di/` and the profiler/baseline files) and
`karaoke_automator.py`, 315 names. Grep for each:
`grep -rnw <NAME> packages karaoke_automator.py tests tools docs README.md CLAUDE.md HANDOFF.md songs.yaml pyproject.toml`.
Re-exports in `__init__.py`, comments and the definition don't count.
Generic names (`login`, `quit`, `search`, …) were checked at their call
sites.

| Name | Where | References | Rec. |
|---|---|---|---|
| `DELAY_BETWEEN_DOWNLOADS`, `MAX_RETRIES`, `LOGIN_URL` | `config.py:19,20,85` | tests (`test_config.py`) only | **delete** + test lines |
| `DOWNLOAD_TIMEOUT`, `SONGS_CONFIG_FILE`, `TRACK_INTERACTION_DELAY`, `SOLO_ACTIVATION_MAX_WAIT`, `FILE_CHECK_INTERVAL`, `SOLO_CHECK_INTERVAL` | `config.py:21,88,44,55,67,68` | none | **delete** |
| `CLICK_HANDLER_DELAY`, `TRACK_SELECTION_MAX_RETRIES` | `config.py:43,53` | tests / `docs/architecture.md:37-38` | **delete** + doc lines |
| `SOLO_ACTIVATION_DELAY` | `config.py:24` | only DI `config_impl.py:40,47` (whose getter only tests read) and baseline_tester | **delete** (`_SIMPLE`, `_COMPLEX`, `_SPECIAL` are live: `track_manager.py:205-216`) |
| `DOWNLOAD_MONITORING_INITIAL_WAIT` | `config.py:69` | baseline_tester only | **delete** |
| `LOGIN_STATUS_SELECTORS` | `selectors.py:18` | none | **delete** |
| `load_session` + its 7 private helpers (`_load_and_validate_session_data` … `_verify_session_restoration`) | `login_manager.py:420-606` | tests only (`test_authentication.py`, `test_session_persistence.py`, `conftest.py:373`) | **delete** + tests |
| `is_session_valid` | `login_manager.py:607` | tests only | **delete** + tests |
| Module-level `load_songs_config`, `validate_configuration`, `get_configuration_summary`; methods `validate_configuration_file`, `get_configuration_summary` | `config_manager.py:327-381` | only each other, the two automator wrappers below, `tests/regression/`, and the broken `debug_track_discovery.py` | **delete** + tests |
| `KaraokeVersionAutomator.validate_configuration`, `.get_configuration_summary` | `karaoke_automator.py:168,172` | none / `tests/regression/test_config_refactor.py:87` | **delete** |
| `_handle_download_popup` | `download_manager.py:868` | none | **delete** |
| `check_for_completed_downloads` | `file_manager.py:475` | only the DI adapter's pass-through (`adapters.py:85-88`), which nothing calls; 4 regression test files | **delete** + adapter method + interface line + tests |
| `cleanup_existing_downloads` | `file_manager.py:229` | tests only | **delete** + tests (also a Phase 3 concern-3 target: removing it closes that) |
| `clear_song_folder` and the `clear_existing`/`cleanup_existing` parameters | `file_manager.py:146,179`; `download_manager.py:110,221` | reached only if a caller keeps the default `True`; every production call passes `False` (`karaoke_automator.py:383,621,782`) | **delete** (removes a dormant `rmtree` on a song folder) |
| `safe_click_with_scroll` | `click_handlers.py:56` | tests only | **delete** + tests |
| `file_operation_safe`, `retry_on_failure` | `error_handling.py:92,123` | tests only; `docs/architecture.md:63-64` | **delete** + tests + doc lines |
| csv_converter: `get_search_variants`, `is_acceptable`, `from_match_results`, `is_high_confidence` (only caller is `from_match_results`) | `artist_normalizer.py:144`, `match_scorer.py:31,35`, `yaml_writer.py:112` | none | **delete** |
| `parse_segments` | `direct_api/trackslevels.py:55` | tests + `probe_track_mapping.py` (kept) | **keep** |
| `validate_audio_content` | `file_manager.py:729` | live on the legacy path (`download_manager.py:705`) | **keep** |
| `final_cleanup_pass` | `file_manager.py:618`, called at `karaoke_automator.py:211` | live, but the default `downloads_dir="downloads"` is relative to the cwd. In the primary checkout that folder holds only May-2026 probe leftovers; real songs are in `DOWNLOAD_FOLDER` | **Phase 3** (concern 3). It has never touched a song folder; pointing it there would be new rename behaviour on finished files. Default if Phase 3 agrees: **delete** **Deleted in fix 3 (2026-12-20)**, with `_needs_cleanup`, `_extract_track_name` and the `__main__` `*.crdownload` glob. |

Not checked: class names, instance attributes, lower-case module names.

## 4. `packages/di/` (439 lines)

- Interfaces: `IProgressTracker` and `IStatsReporter` each have a real
  adapter plus a Null object, and production never uses
  `NullStatsReporter`. `IFileManager`, `IChromeManager` and `IConfig` have
  one implementation each. Production never calls
  `container.get(IConfig)`.
- Only consumer: `karaoke_automator.py:85-94` builds the **legacy**
  `DownloadManager` through it. The automator, `TrackManager`,
  `LoginManager` and the whole direct-API path use concrete classes.
- The adapters leak. `FileManagerAdapter` forwards four private `_`
  methods behind `hasattr` guards, because `DownloadManager` calls them.
  `IChromeManager.quit_driver` is bridged to `quit()`.
- Tests: `test_dependency_injection.py` (38 tests) tests DI itself. The
  behaviour tests build `DownloadManager(...)` directly with mocks (12
  calls); none swaps an implementation through the container.

**Rec.: Phase 4.** It doesn't pay for itself, but it serves only the legacy
path. Phase 4 decides that path's role, so a removal plan (a refactor, not
a deletion) belongs there.

**Outcome (2026-12-20):** removed in its own PR after Phase 4 step 3
(candidates doc § D). `DownloadManager` is built from the concrete classes;
nothing relied on the `quit_driver` bridge.

## 5. `packages/csv_converter/` (1,130 lines, no tests)

Imported only by `tools/csv_to_songs.py:21,29,30`; documented in
`README.md:55-64`. **Keep** (dead methods in § 3).

## 6. Follow-ups that are not deletions (Phase 6 or a small fix)

- `tools/csv_to_songs.py` has no `sys.path` setup, so
  `python tools/csv_to_songs.py` likely fails to import `packages`
  (NOT TESTED). The README also runs it as `python csv_to_songs.py`.
- `tools/README.md` lists 9 inspection scripts, and 7 of them don't exist
  (`inspect_download_button`, `inspect_login_form`,
  `inspect_mixer_after_login`, `inspect_mixer_controls`,
  `inspect_solo_buttons`, `test_page_inspection`, `verify_login_status`).
  It omits `csv_to_songs.py` and `probe_track_mapping.py`.
  `tests/README.md:11-24` and `tests/test_suite_readme.md` carry the same
  stale list.
- `/Users/victorbrilon/Code/kv-downloader/downloads/` (gitignored, in the
  primary checkout) holds only May-2026 probe output. It is the user's
  local data, so it is listed here and not touched.
