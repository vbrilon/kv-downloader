# Phase 3 codebase review: findings (2026-12-19)

Routed from the CLAUDE.md doc index. Context: the 2026-12-19 review plan (deleted; `docs/decisions.md`, "2026-12-20: codebase review complete")
§ Phase 3. Four read-only Fable reviewers, one per concern (C1 direct-API,
C2 orchestration, C3 file finalisation, C4 legacy download), reviewed
`main` @ `0a8a817`. Each ran the unit suite (PASS, 475 passed) and nothing
live. The executing session re-read the cited code for every finding below.

Raw IDs (C1-3, C4-1, …) are the reviewers'. Findings that several reviewers
raised are merged under one `F` ID. **Severity:** Critical = can report
false success, or lose or delete a track; Important = fails loudly but
wrongly; Minor. **Trigger:** *seen* (in a log or doc), *code* (path read
end to end, not seen live), *suspected* (depends on site behaviour nobody
has observed).

The 503 hypotheses and the conditions for staying on direct-API after a
503: [`2026-12-19-basket-503-hypotheses.md`](2026-12-19-basket-503-hypotheses.md).

## Accepted findings

### Critical

| ID | Raw | Finding | Where | Trigger | Proposal |
|---|---|---|---|---|---|
| F1 | C2-1, C1-4 | Direct-API failures and cascade-abort skips never enter `failed_downloads`; `_missing_track_files` ignores tracks never marked downloaded. The run prints "All tracks downloaded successfully!" with tracks missing. Cascade skips also miss the stats (`record_track_completion` without `record_track_start` is a no-op). | `karaoke_automator.py:476-489`, `:549-571`, `:693-706`, `:854-868`; `stats_reporter.py:60-62` | code (offline demo) | Summary built from "every expected track has its `.mp3`"; record every permanent non-success. |
| F2 | C2-5, C1-4 | An uncaught exception (raw `requests` error from the two unguarded `session.get` calls, `InvalidMP3UrlError`, `BotChallengeError`, `WebDriverException`) aborts every remaining song; the `except` path still prints the success line; the process exits 0. | `karaoke_automator.py:204-212`, `:1006`; `direct_downloader.py:324`, `:348` | code | Catch per song; wrap `requests` errors as direct-API failures; never print success on the abort path; non-zero exit. |
| F3 | C2-2 | A song with no tracks found, or whose re-login fails, ends as `completed` with 0/0 (or no stats entry), and the summary says success. | `karaoke_automator.py:231-238`, `:892-896`; `stats_reporter.py:98-99` | code (demo) | Song-level failure list in the summary. |
| F4 | C2-7 | A retry that raises drops its track from `failed_downloads` (removed before the attempt, re-added only on `False`). | `karaoke_automator.py:799`, `:835` | code (demo) | Remove only on success. |
| F5 | C1-2 | `_fetch_mp3` accepts any HTTP 200 body: empty, HTML, or truncated without Content-Length. Logged as success, and every re-run skips it (existence-only check). Short reads *with* Content-Length are caught, but only by urllib3 2.x's `enforce_content_length=True` default (verified: urllib3 2.8.1). | `direct_downloader.py:504-522` | code (localhost demo) | Check size > 0, size == Content-Length when present, MP3 header, not `text/html`. |
| F6 | C1-3 | After an MP3 fetch failure `_last_hash` is not advanced. Next track: on a labelled URL, a spurious mismatch and a second basket.php (a second render in flight, see F7); on the hash-only fallback, the previous track's audio saved as this one. | `direct_downloader.py:296-306` | code (mock demo) | Advance `_last_hash` right after `_poll_for_fresh_url` returns. |
| F7 | C1-1 | Only a 503 moves the song to the browser. A `MixGenTimeout`, the mismatch re-basket (`:414`) and the Fastly challenge retry also leave a render in flight; a late render then passes the label gate, because the label follows the cart, not the audio (`2026-10-13-basket-503-shifted-audio.md:43-51`). Logged `[verified …]`. | `karaoke_automator.py:397-408`, `:464`; `direct_downloader.py:414`, `:433-437` | suspected (mechanism documented for 503s only) | Treat these like a 503, pending the hypotheses doc's experiment. |
| F8 | C3-1, C4-1 | The browser path accepts any recent audio file that is new or still has its raw `*Custom_Backing_Track*` name, and renames it to the current track. Identity is never checked (`track_match` at `:665` is computed and unused). A late file from track A becomes `B.mp3`, then the song shifts by one. The permissive "EXISTING unprocessed" clause accepted 4 of 7 tracks in the last log. | `download_manager.py:660-674`, `:751-797`; `file_manager.py:422-455` | code (demo); trigger suspected | Parse the server label from the raw filename (`extract_track_label`) and require it to match; snapshot before the click. |
| F9 | C2-3, C1-6, C4-2 | Key and intro count are set once per song. A page reload (mid-song Fastly fallback, headless CAPTCHA swap, Tier 2 retry of an earlier song) resets them, and later browser downloads are saved at key 0 / page-default precount as success. `download_current_mix` ignores its `key_adjustment`. | `karaoke_automator.py:261`, `:277-288`, `:460`, `:137`; `track_manager.py:543-544`; `download_manager.py:218` | code; reset per `2026-05-09-mixer-state-capture.md` | Re-run `_setup_mixer_controls` after any navigation before a browser download. Moot while no song sets `key` (current `songs.yaml`: none). |
| F10 | C3-2, C2-10, C4-12 | `cleanup_partial_downloads` deletes every `.crdownload` at song start, including a finished track reverted to that name, before the re-download succeeds; the deletion syncs to Dropbox. Log gives only a count. | `file_manager.py:163-184`; `karaoke_automator.py:290-299` | code; precondition seen 2026-12-19 | Quarantine (rename to `*.leftover`) and log name and size. |
| F11 | C3-3, C1-8 | `_fetch_mp3` opens `<track>.mp3.part` with `"wb"` and unlinks it in `finally`: a reverted finished `.part` is destroyed by a failed re-fetch. | `direct_downloader.py:512-521` | code (demo) | Move an existing `.part` aside first. |

### Important

| ID | Raw | Finding | Where | Proposal |
|---|---|---|---|---|
| F12 | C2-4, C3-4 | Re-run skip and missing-file check test existence only: a 0-byte or junk `<track>.mp3`, a changed `key`, or a same-titled song from a later run is "already downloaded". README:130 claims filenames show the key; none do. | `karaoke_automator.py:626-662`, `:703-706` | Size floor + header check; known-issue line for key/title. |
| F13 | C2-6 | Stats miscount: each 503 and each Fastly retry adds an "attempted" (last log: 9 attempted for 7 tracks, all fine); a failed-then-retried track stays failed and makes the song `partial`; a successful missing-file retry counts twice. | `karaoke_automator.py:523`, `:592`; `stats_reporter.py:54-85` | One final state per (song, track index). |
| F14 | C4-3 | `adjust_key` returns True when the final key differs or can't be read. | `track_manager.py:795-805` | Return False on mismatch. |
| F15 | C4-4 | Browser-path validation errors (missing file, bad header, < 1 MB) are logged and ignored; success is recorded anyway. | `download_manager.py:640-658`, `:691-705` | Fail the track on errors. |
| F16 | C4-5 | The 30 s modal wait proceeds on timeout; a stale open modal from the previous track satisfies the next track's readiness check at once. | `download_manager.py:199-210`, `:523-569` | Verify the modal closed before each click. |
| F17 | C3-5 | `quit()` waits up to 60 s on any `.crdownload` anywhere in the library (recursive glob), incl. a reverted track; runs at exit, on Ctrl-C and twice per headless CAPTCHA swap. | `chrome_manager.py:181-214` | Scope to the current song folder. |
| F18 | C1-5 | The per-track log says `verified 'X'` on the hash-only fallback too. | `karaoke_automator.py:531-534`; `direct_downloader.py:416-424` | `verified` flag on `DownloadResult`. |
| F19 | C1-7 | `capture_session` reloads the page when the URL string differs (redirect, normalisation), after intro count was set; precount then reads the page default. Nothing checks `precount == '1'`. | `session_capture.py:194-196`; `karaoke_automator.py:343-344` | Warn or fail on precount != 1. |
| F20 | C4-6 | Solo verification hard-codes `.track[data-index]`, while `TRACK_ELEMENT_SELECTOR` also allows `.custom__mixer-track-line` (A/B markup). In that bucket every browser download fails. Not seen. | `download_manager.py:1010`; `track_manager.py:470` | Use the shared selector builder. |
| F21 | C3-6 | If the song folder can't be created, tracks are written to the library root, overwriting same-named tracks of other songs. | `file_manager.py:158-161` | Raise instead. |

### Minor

| ID | Raw | Finding |
|---|---|---|
| F22 | C2-8, C4-11, C3 verdict | `final_cleanup_pass` scans cwd `./downloads`, never the library; pointed at the library it would rename any `.mp3` > 50 chars. **Reviewers agree: delete** it, `_needs_cleanup`, `_extract_track_name` and the call at `karaoke_automator.py:194-199` (Phase 2 default). |
| F23 | C3 verdict | The `__main__` `finally` glob (`karaoke_automator.py:1030-1044`) is non-recursive on the library root and runs after `quit()`: matches nothing. Delete. |
| F24 | C2-9 | Exit code is always 0; SIGINT handler `sys.exit(0)` skips summary and stats. |
| F25 | C2-11, C4-10 | `InvalidSessionIdException`/`NoSuchWindowException`, re-raised on purpose (`download_manager.py:252-255`), are caught as ordinary failures (`karaoke_automator.py:607`, `:767`). |
| F26 | C4-7 | Solo verification check 2 fails open (`other_solos_inactive` defaults True). |
| F27 | C4-8 | First solo after a reload waits ~8.75 s (no wait after `driver.get`). |
| F28 | C4-9 | The 3 bare `except:` (`download_manager.py:902/910/913`): none returns success; narrow to `InvalidSelectorException`, `StaleElementReferenceException`, `ElementClickInterceptedException`, `ElementNotInteractableException`, `JavascriptException`. Two close selectors use `:contains`, invalid CSS. The `display:none` fallback can hide later modals. **Phase 4 step 3** deleted the `:contains` selectors; **Phase 6** narrowed the 3 to `except Exception:` (user's choice; Ctrl-C now propagates). The `display:none` fallback is recorded in `docs/known-issues.md`, "Leftovers from the Phase 2 deletions". |
| F29 | C3-7 | `clean_downloaded_filename` swallows rename failures and returns the raw path; the caller reports success (feeds F8). |
| F30 | C1-9 | begin_download status never checked (an expired session looks like a render stall); the 503 error has no elapsed time or body. |
| F31 | C1-10 | `parse_mixer_script` requires `setPannings`, whose value is never used: a transient capture miss sends the song to the browser. Duplicate track names unchecked (suspected). **Premise wrong, closed 2026-12-20:** the value is sent (`_call_basket` copies every captured param), so it stays required (`docs/decisions.md`, "F31 closed, F32 fixed"). |
| F32 | C3-9 | Missing download root after Chrome starts leaks the Chrome process. **Fixed 2026-12-20:** folders are set up before Chrome starts. |
| F33 | C3-8 | Start detection fires on any audio event in the folder (opens the door to F8; costs time on its own). **Fixed in Phase 4 step 2:** the browser path no longer calls it; the monitor counts only files new since the click. |

## Rejected

- **C2-9, sub-claim** "the 3 bare `except:` can swallow the SIGINT
  `SystemExit`": `_check_and_handle_inline_popups` runs in the monitor
  worker thread (called at `download_manager.py:565` inside the target of the
  `Thread` at `:446`); signal handlers run in the main thread, which is
  blocked in `monitor_thread.join()` (`:379`). The exit-code half stands (F24).
  **No longer true since Phase 4 step 1:** F16 added a main-thread call
  (closing a stale dialog before the click), so the rejection's premise
  broke; fixed in Phase 6. Lesson: a rejection that rests on *where* code
  runs expires when a caller is added; re-check rejections that cite a call
  site whenever a change adds a caller.
- **F31's "the value is never sent"** was wrong: `_call_basket` copies the
  whole `template_params` dict into the request. Lesson: before acting on a
  "never used" finding, trace consumers that pass the whole container
  (`dict(...)`, `**kwargs`, `urlencode(params)`), not only reads by key.

## Proposed fix order

Critical first, then by how often the path runs. Each item is one plan,
both gates, TDD, one PR and a smoke run (plan § Phase 3).

1. **Honest reporting** (F1–F4, F13, F24, F25): every run.
   `karaoke_automator.py`, `stats_reporter.py`. F2's wrapping of raw
   `requests` errors as direct-API failures is left to item 2.
2. **Direct-API safety** (F5, F6, F11, F18, F30): every run.
   `direct_downloader.py`.
3. **File safety** (F10, F17, F21, F22, F23): `file_manager.py`,
   `chrome_manager.py`, `__main__`.
4. **Mixer state after reload** (F9, F19): only matters with `key` set or
   precount off; current `songs.yaml` sets no key.
5. **F7** waits on the hypotheses doc's live experiment.
6. **Legacy path** (F8, F14–F16, F20, F26–F29, F33): waits for the Phase 4
   decision, per the plan. F8 is Critical: its fix is the first concern-4
   item whatever Phase 4 picks, unless the path is removed.
7. **F12**: size/header floor with item 2. Key change: the user decided a
   song at a different key is a separate download (`docs/decisions.md`,
   "Phase 3 outcome"); fixed with item 4. Same-title songs from different
   runs: known-issue entry.

## Feed for Phase 4: code none of the download paths reaches

Verified by the reviewers' greps (all at `0a8a817`):

- `_does_file_match_track` (`download_manager.py:803-857`): result unused.
- `key_adjustment` param of `download_current_mix`; `self.song_path`
  (`download_manager.py:119`, write-only, "moved automatically" log has no mover).
- `track_index is None` branches (`download_manager.py:81-90`,
  `track_manager.py:408-412`): both callers pass an index.
- Close selectors 2–6 and the hide fallback (`download_manager.py:883-911`).
- `validate_audio_content(expected_properties=…)` branch (`file_manager.py:667-674`).
- `clean_downloaded_filename` steps 1–2 (`file_manager.py:392-420`): overwritten when `track_name` is given.
- `safe_click` (`packages/utils/click_handlers.py:14`); `'element'` track key (`track_manager.py:146`); `'vocal'` return of `_detect_track_type`.
- `SOLO_ACTIVATION_DELAY_SIMPLE = 7.0` never applies (`max(8, …)`, `track_manager.py:323`).
- The completion-monitor thread is started and joined at once (`download_manager.py:376-379`): no concurrency.
- `FileManager.wait_for_download_to_start` (whole method, not only its polling fallback): no production caller since Phase 4 step 2; only `packages/di/` (interface, adapter) and tests. A step 3 candidate.
- `chrome_manager.py:19-23` `except ImportError` fallback.
- `trackslevels.parse_segments`/`Segment`, `MixerTrack.is_click`, captured `template_params["trackslevels"]`: tools and tests only.
- `DirectDownloader.song_url`: write-only.
- `karaoke_automator.py`: `except KeyboardInterrupt` (`:1008`, a SIGINT handler exits first), `hasattr(automator, 'driver')` fallbacks (`:970-976`, `:1021-1028`), `show_progress=False` branches (CLI always passes True), `finally: pass` (`:213-215`).

**Legacy worst case** (C4 arithmetic, constants verified in code): ≈ 290 s
per attempt; a render that never arrives costs 90 s, a spurious "started"
180 s. No cascade abort on the browser path and 3 attempts per track: an
11-track song failing throughout takes 49.5–99 min.
`docs/known-issues.md` ("N × ~90 s × 3") understates it. (Bounded since Phase 4
step 2: ≈ 4.5 min; `docs/known-issues.md`, "Legacy Selenium fallback timeouts unbounded".)

## Doc drift found (fix with the change that touches the code, or Phase 6)

- `docs/known-issues.md`: ~~naming code is `file_manager.py:425`, not ~572~~ (fixed in fix 3);
  ~~"nothing checks for a short read" is stale~~ (fixed in fix 2);
  ~~"No audio is lost" holds only until the next run (F10)~~ (fixed in fix 3); ~~legacy wait
  arithmetic understated~~ (fixed in Phase 4 step 2).
- ~~`README.md:120-130`: files in `downloads/`, key in filenames~~ (fixed: key folders in fix 4, `DOWNLOAD_FOLDER` in Phase 6).
- `docs/architecture.md`: ~~direct-API failures "recorded as failed"
  (F1); poll description omits the label gate; "117+ unit tests"~~ (fixed by Phase 6);
  ~~"audio validation confirms" (F15)~~ (fixed in Phase 4 step 1).
- `docs/baselines/2026-05-09-direct-api-baseline.md`: `max_wait` 60 (code 25),
  MixGenTimeout routed through retry tiers (no longer). Left as is: a dated
  measurement, and newer baselines win.
- `docs/investigations/2026-10-13-basket-503-shifted-audio.md` § Fix:
  ~~browser path "waits for the site's own modal" (best-effort, F16)~~
  (fixed in Phase 4 step 1); the mismatch re-basket still re-sends (F7).
- ~~`docs/investigations/2026-12-19-dead-code-inventory.md:111`: stale line numbers~~ (row marked deleted in fix 3).
- ~~`docs/site-flow/selectors.md`: track row listed as `.track` only (F20)~~ (fixed in Phase 4 step 1).
- Code comments: ~~`download_manager.py:470-471` ("5 minutes", "every 2 s"
  vs 90 s, 1 s)~~ (fixed in Phase 4 step 1); ~~`karaoke_automator.py:442-446` (headless raises: no,
  it pops a visible browser)~~ (fixed in Phase 6); ~~`file_manager.py:164`,
  `karaoke_automator.py:291-296` (`.crdownload` = interrupted only)~~ (fixed in fix 3);
  ~~`FileManager.validate_audio_content` docstring ("detect mismatched tracks")~~ (fixed in Phase 4 step 1); ~~`direct_downloader.py:7`,
  `:56-59`, `:70`~~ (fixed in fix 2).
