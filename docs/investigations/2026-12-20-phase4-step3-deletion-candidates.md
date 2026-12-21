# Phase 4 step 3: deletion candidates (evidence table)

Routed from the CLAUDE.md doc index and the review plan
(Phase 4 step 3 of the 2026-12-19 review plan (deleted; `docs/decisions.md`, "2026-12-20: codebase review complete")). Input: the
findings doc's "Feed for Phase 4", the dead-code inventory § 4 (`packages/di/`),
known-issues "Leftovers from the Phase 2 deletions", and the deferred minors
from Phase 4 step 2. Re-checked by grep at `f46a310` (main after PR #39);
line numbers are from that commit. **Outcome (2026-12-20):** the user approved
A1–A4, B1–B8 and C1, and they were deleted in PR #40 (`docs/decisions.md`,
"Phase 4 step 3 deletions"). Deleting A2 left the file-info cache and
`FILE_OPERATION_MAX_WAIT` with no caller; the user approved those too (see
"Found while deleting"). D waits for its own PR.

"Callers" counts production code (`karaoke_automator.py`, `packages/`,
`tools/`); tests and docs are listed apart. The grep for each row is the
symbol name over `*.py` and `*.md`, excluding `lib/`.

## A. Functions and methods nothing calls

| # | Item | Callers | Tests / docs | Rec. |
|---|---|---|---|---|
| A1 | `DownloadManager._does_file_match_track` (`download_manager.py:998-1052`) | none (definition only) | none | **delete** |
| A2 | `FileManager.wait_for_download_to_start` (`file_manager.py:192-~388`) and its interface/adapter methods (`di/interfaces.py:36`, `di/adapters.py:41-44`) | none since PR #39 (`test_browser_time_limits.py:271` asserts it is *not* called) | `test_download_detection_regression.py` (its subject), `test_dependency_injection.py:482,635-639,674,707-710` | **delete**, with its tests |
| A3 | `safe_click` (`utils/click_handlers.py:14`, re-exported in `utils/__init__.py:3,14`) | none (`test_solo_button_detection.py:234` asserts track_manager no longer imports it) | `test_click_handlers.py` (its subject) | **delete**, with its tests |
| A4 | `DownloadManager._update_progress_if_needed` and context key `next_progress_update` (`download_manager.py:951-959`, `:607`) | one call (`:739`) that can never act: it runs only when there are no partials and acts only when there are (gate 2, step 2) | 4 stubs in `test_completion_debug.py` | **delete** (the browser "downloading N %" line has not shown since step 2; the "📊 Download in progress" log stays) |

## B. Branches and parameters no input reaches

| # | Item | Why unreachable | Rec. |
|---|---|---|---|
| B1 | `download_all_tracks_direct_api` loop-top `if not self.direct_api` (`karaoke_automator.py`, step 2) | `direct_api` turns False only inside the clearing function, and the caller breaks right after | **delete** |
| B2 | `track_index is None` lookup in `_setup_download_context` (`download_manager.py:151-160`) and the `track_index=None` defaults on `_retry_solo_activation` / `_finalize_solo_activation` with their `is not None` check (`track_manager.py:395,435,441`) | every caller passes an index (`karaoke_automator.py:792,999`; `track_manager.py:347-348,404`) | **delete** the lookup; keep the `if track_index` guard on the progress update |
| B3 | `validate_audio_content(expected_properties=…)` (`file_manager.py:470,566-568`, `di/interfaces.py:46`) | no caller passes it | **delete** the parameter and branch |
| B4 | `clean_downloaded_filename` steps 1–2 (`file_manager.py:389-~440`) | its one caller (`download_manager.py:908`) always passes `track_name`, and step 3 then builds the name from `track_name` alone | **delete** steps 1–2; make `track_name` required |
| B5 | `self.song_path` (`download_manager.py:189`), the "moved automatically" log (known-issues, fix 6 note) | write-only; no code moves anything | **delete** both |
| B6 | `button:contains(…)` close selectors in `_check_and_handle_inline_popups` (`download_manager.py:1081-1082`) | `:contains` is not CSS: Selenium raises, the bare `except` skips it | **delete** the two selectors (the function itself still runs before each click) |
| B7 | `DOWNLOAD_FOLDER` `except ImportError` fallback (`chrome_manager.py:20-24`) | `packages.configuration` always exports it | **delete** |
| B8 | `DirectDownloader.song_url` (`direct_downloader.py:300`) | write-only | **delete** |

## C. Test-only leftovers

| # | Item | Evidence | Rec. |
|---|---|---|---|
| C1 | `sample_session_data` / `expired_session_data` fixtures (`tests/conftest.py:268-320`), their 2 demo tests (`test_shared_fixtures_demo.py:87,175`), their section in `tests/SHARED_FIXTURES_GUIDE.md:139-160` | model the pickled session file removed in PR #29 (known-issues "Leftovers") | **delete** |

## D. `packages/di/` (426 lines): a refactor, not a deletion

Its only production consumer builds the browser path's `DownloadManager`
(`karaoke_automator.py:19,119-127`); `DownloadManager` imports the
interfaces for type hints (`download_manager.py:37`). The adapters forward
private `FileManager` methods behind `hasattr` guards. Tests: 
`test_dependency_injection.py` (DI itself) and 5 files that wrap
`FileManager` in `FileManagerAdapter`. Inventory § 4 has the detail.

Removing it means building `DownloadManager` from the concrete classes,
updating those 5 test files, and deleting the 38 DI tests. It changes how
the browser path is wired, so it needs a smoke run.

**Rec.: do it as its own PR after A–C**, so a wiring problem can't hide in
a large deletion diff. Or keep it: it costs reading time, not run time.

**Outcome (2026-12-20): removed** (branch `feature/remove-di`). The 38 DI
tests and the 2 DI-only tests in `test_download_detection_regression.py`
went with it; the 5 test files pass the real `FileManager`. The one
unguarded progress call (`_setup_download_context`) is now guarded, so no
null object was needed. `watchdog` left `requirements.txt` (no importer).

## E. Dropped from the feed (no longer dead, or not worth it)

- `except KeyboardInterrupt` in `karaoke_automator.py` (`:227`, `:1250`):
  live since fix 3; the SIGINT handler raises it so the run prints its
  summary.
- `hasattr(automator, 'driver')` fallback (`:1267`): a guard on a cleanup
  path; removing it saves 8 lines and risks Chrome left open. Keep.
- `SOLO_ACTIVATION_DELAY_SIMPLE = 7.0` never applies (`max(8, …)`,
  `track_manager.py:354`): removing it changes a timing constant, which is
  Phase 5 (measured waits), not a deletion.
- `'element'` track key, `"vocal"` return of `_detect_track_type`,
  `show_progress=False` branches, thread started and joined at once: dead
  in effect but harmless one-liners or structure; removing them changes
  code a reader can follow today for no gain.
- `key_adjustment` of `download_current_mix`: live since step 1 (it sets
  the gate's `expected_key`, `download_manager.py:319`).
- `trackslevels.parse_segments`/`Segment`, `MixerTrack.is_click`:
  used by `tools/probe_track_mapping.py` (a kept tool). Keep.
- The single `try` around the partial scan and the float in the readiness
  warning (step 2 minors): small fixes, not deletions; Phase 6.

## Found while deleting

- **With A2:** `FileManager`'s 2-second file-info cache
  (`_invalidate_cache_if_expired`, `_get_cached_path_info`,
  `_cache_path_info`, `_get_file_info`, `_scan_directory_cached`), the
  `_matches_karaoke_patterns` helper, their DI-adapter forwarders and the
  `FILE_OPERATION_MAX_WAIT` setting: only the deleted method used them.
  Approved by the user at a second ⏸ and deleted.
- **With A1 and A4:** `TRACK_MATCH_MIN_RATIO` and
  `PROGRESS_UPDATE_LOG_INTERVAL`, constants only those functions read.
  Deleted with them.
