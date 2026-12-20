# Direct-API safety (Phase 3 fix 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A direct-API track counts as downloaded only when a real MP3 of the requested track is on disk; the downloader never destroys an earlier file; a network error fails one track (or moves the song to the browser when a render may be in flight), never the song or run; plus fix 1's seven deferred minors.

**Architecture:** A new pure module `packages/utils/track_files.py` holds the "is this a usable track file" test and the set-aside helper. `direct_downloader.py` validates what it fetches, wraps `requests` errors, tolerates failed polls, and reports per-track verification. `karaoke_automator.py` uses the shared test for re-run skips and the end-of-run check, sets junk files aside before downloading, and sends `DirectAPIRequestError` to the browser like a 503. `stats_reporter.py` gets two small fixes.

**Tech Stack:** Python 3.14, `requests` 2.34.2, pytest with `unittest.mock`.

**Spec:** [`2026-12-20-direct-api-safety-design.md`](2026-12-20-direct-api-safety-design.md) — decisions 1–8 with their reasons; read it first. Findings: `docs/investigations/2026-12-19-codebase-review-findings.md` (F2, F5, F6, F11, F12, F18, F30). Minors: `docs/handoff-2026-12-20-0119.md` § "Deferred minors".

## Global Constraints

- Work in the worktree `.claude/worktrees/fix2-direct-api-safety`, branch `feature/fix2-direct-api-safety`.
- `PY=/Users/victorbrilon/Code/kv-downloader/bin/python`. Tests run from the worktree root (puts the worktree's `packages/` first), under a process cap and time limit, output to a file in the session scratchpad (`$SCRATCH`), then read the file: `(ulimit -u $(( $(ps -A -o user= | grep -c "^$USER") + 300 )); timeout 300 $PY -m pytest tests/unit/ -q > $SCRATCH/out.txt 2>&1; echo rc=$?)`. Never pipe into `tail`/`head`. Baseline: 521 passed, 11 deselected.
- Lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>`; no new errors versus `main`.
- `MIN_TRACK_BYTES = 256 * 1024`. Set-aside suffix: `.leftover`, then `.leftover.1`, `.leftover.2`, …
- MP3 header: bytes start with `b"ID3"`, or `len >= 2 and b[0] == 0xFF and b[1] & 0xE0 == 0xE0`.
- **Doc edits go in the task whose code makes the old text false** (review plan ground rule: doc-drift before each code commit). One home per fact: the *how* of the usable-file test and `.leftover` lives in `docs/architecture.md` § "End of run"; the basket/begin_download error split in § "Reliability: the fallback chain"; the *why* and the measurement in the `docs/decisions.md` entry (Task 7); `docs/known-issues.md` keeps only residual limits and links.
- No live run inside the tasks; see "After the tasks".

## Review Focus

1. A re-run over a library whose tracks were all downloaded earlier skips every one (633/633 are ≥ 5.6 MB and start with `ID3`). Task 1 `test_real_shaped_track_is_usable`, Task 5 `test_real_track_is_skipped_on_rerun` (guard: passes before and after).
2. A browser retry of a track whose junk `.mp3` was set aside lands as `<track>.mp3`. Task 5 `test_attempt_track_download_sets_aside_junk_first`.
3. A transient blip on one `begin_download.html` poll doesn't fail the track (Task 4 `test_one_failed_poll_then_success`); after a failed fetch the next track is judged against the accepted render (Task 3 `test_failed_fetch_still_advances_last_hash`).
4. A CDN Fastly challenge (defensive; never observed — the Fastly doc never mentions `recis.io`) raises `BotChallengeError` at once. The orchestrator's single retry re-sends basket.php and waits for a *new* render (the hash stays advanced, so nothing is left in flight); if none comes, the track fails honestly with `MixGenTimeout`. Task 2 `test_challenge_page_raises_bot_challenge`, Task 3 `test_retry_after_fetch_challenge_needs_a_new_render`.
5. An existing `.part` (a reverted finished track) survives every fetch outcome: success, mid-stream error, HTML answer. Task 2's three `.part` tests.

---

### Task 1: `track_files` module

**Files:**
- Create: `packages/utils/track_files.py`
- Test: `tests/unit/test_track_files.py`
- Modify: `tests/automator_helpers.py` (add `FAKE_MP3`, `write_track`)

**Interfaces (produces):**
- `MIN_TRACK_BYTES: int = 262144`
- `has_mp3_header(head: bytes) -> bool`
- `is_usable_track(path: Path) -> bool` — False when the path doesn't exist (`FileNotFoundError`) or isn't a regular file; True when `st_size >= MIN_TRACK_BYTES` and the first 3 bytes pass `has_mp3_header`; False when it was read and is too small or has a bad header. **Any other `OSError` propagates** (an unreadable file is never treated as junk).
- `set_aside(path: Path) -> Path` — renames `path` to the first free name among `path.name + ".leftover"`, `+ ".leftover.1"`, … in the same folder (check-then-`os.rename`; single process, race accepted); returns the new path; logs WARNING via `logging.getLogger(__name__)`: `set aside {old name} ({size} bytes) as {new name}`. `OSError` propagates.
- `tests/automator_helpers.py`: `FAKE_MP3: bytes = b"ID3" + b"\x00" * MIN_TRACK_BYTES`; `write_track(path: Path, data: bytes = FAKE_MP3) -> Path`.

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_track_files.py`, importing `packages.utils.track_files`):
  - `test_id3_and_frame_sync_are_headers`: True for `b"ID3\x04"`, `b"\xff\xfb\x90"`, `b"\xff\xe0\x00"`; False for `b""`, `b"\xff"`, `b"<!D"`, `b"\xff\x1f\x00"`, `b"mp3"`.
  - `test_real_shaped_track_is_usable`: `b"ID3" + b"\x00" * 3_000_000` → True.
  - `test_small_file_is_not_usable`: `b"ID3" + b"\x00" * 1000` → False.
  - `test_junk_header_is_not_usable`: `b"<html>" + b"\x00" * MIN_TRACK_BYTES` → False.
  - `test_missing_and_directory_are_not_usable`: missing → False; a directory → False.
  - `test_unreadable_file_raises`: monkeypatch `Path.open` (or `open` in the module) to raise `PermissionError` for a big file → `pytest.raises(PermissionError)`.
  - `test_set_aside_renames_and_logs` (caplog WARNING): `X.mp3` → returns `X.mp3.leftover`; original gone; bytes intact; message has both names and the size.
  - `test_set_aside_never_overwrites`: with `X.mp3.leftover` and `X.mp3.leftover.1` present, `X.mp3` → `X.mp3.leftover.2`; the first two keep their bytes.
- [ ] **Step 2:** Run the file; expected: ImportError at collection.
- [ ] **Step 3:** Implement the module and the helpers.
- [ ] **Step 4:** Run the file; expected: 8 passed.
- [ ] **Step 5:** Commit `feat: usable-track check and set-aside helper (fix 2)`.

### Task 2: validate the fetched MP3; keep any existing `.part` (F5, F11)

**Files:**
- Modify: `packages/download_management/direct_api/direct_downloader.py` (`_fetch_mp3`; `MP3FetchError` docstring: "network error, non-200, or a body that isn't a whole MP3")
- Test: `tests/unit/test_direct_downloader.py`
- Docs: `docs/known-issues.md` § "Slow direct-API MP3 transfers": drop the "nothing checks for a short read today" claim (a short read is now rejected); `docs/architecture.md` `direct_downloader.py` row: add "rejects a fetched body that isn't a whole MP3; sets an existing `.part` aside".

**Interfaces:** Consumes `MIN_TRACK_BYTES`, `has_mp3_header`, `set_aside` (Task 1); `is_challenge_html`, `BotChallengeError` (already imported). `_fetch_mp3(url, dest) -> int` keeps its signature. `BotChallengeError` must pass through `_fetch_mp3`'s `except Exception` wrapper (add `except BotChallengeError: raise` beside `except MP3FetchError: raise`) and through `_fetch_mp3_with_retry` (catches only `MP3FetchError`).

Order inside `_fetch_mp3`, **with steps 1–3 before the existing `try/finally` that unlinks `part`**: (1) define `part`; if it exists, `set_aside(part)`; (2) status check (existing); (3) if `Content-Type` contains `text/html` (case-insensitive): `is_challenge_html(r.text)` → `BotChallengeError("MP3 fetch returned a Fastly bot challenge")`, else `MP3FetchError` naming the content type; (4) stream to `part` (existing); (5) before `os.replace`: size 0 → `MP3FetchError("empty body")`; `Content-Length` present, no `Content-Encoding`, `int(...) != size` → `MP3FetchError` with both numbers; `size < MIN_TRACK_BYTES` → `MP3FetchError` with the size; first 3 bytes of `part` fail `has_mp3_header` → `MP3FetchError` with their repr. (The `set_aside` at (1) happens after `session.get` returns, inside the `with`; it's fine either side of the status check as long as it precedes the `try/finally`.)

- [ ] **Step 1: Update fixtures (no behaviour change yet).**
  - `_mock_response(status_code=200, text="", content=b"", headers=None)`: `r.headers = requests.structures.CaseInsensitiveDict(headers or {})`.
  - `from tests.automator_helpers import FAKE_MP3`. Replace the 10 `content=b"mp3…"` fixtures (lines 183, 204, 353, 391, 414, 418, 587, 608, 650, 677) and `test_download_track_full_flow`'s `mp3_bytes` with `FAKE_MP3`, except the two-track test (414/418) which uses `FAKE_MP3 + b"1"` and `FAKE_MP3 + b"2"`. Update the matching assertions at 362-363, 400, 425-426, 594, 679 (`== 9` → `== len(FAKE_MP3)`), 680.
  - Move `_stream_then` out of `TestAtomicMp3Write` to module level as `_stream_then(exc)` (yields `FAKE_MP3[:10]` then raises `exc`); update its two callers.
  - Run the file; expected: all existing tests pass.
- [ ] **Step 2: Write the failing tests** (class `TestFetchedBodyIsAnMp3`, calling `_make_dl(session)._fetch_mp3(CDN_URL_NEW, tmp_path / "t.mp3")`):
  - `test_empty_body_is_rejected`: `b""` → `MP3FetchError`; `tmp_path` empty after.
  - `test_html_content_type_is_rejected`: headers `{"Content-Type": "text/html; charset=utf-8"}`, text `"<html>login</html>"` → `MP3FetchError`; no `t.mp3`.
  - `test_challenge_page_raises_bot_challenge`: same header, text `CHALLENGE = '<html><script src="/_fs-ch-abc/x.js"></script></html>'` (module constant; `is_challenge_html` keys on `/_fs-ch-`) → `BotChallengeError`; and `_fetch_mp3_with_retry(CDN_URL_NEW, dest, 3, 0.0)` raises it with `session.get.call_count == 1`.
  - `test_short_read_against_content_length_is_rejected`: headers `{"Content-Length": "999999"}`, content `FAKE_MP3` → `MP3FetchError` naming `999999` and `len(FAKE_MP3)`.
  - `test_short_body_without_content_length_is_rejected`: `FAKE_MP3[:1000]` → `MP3FetchError`.
  - `test_content_length_ignored_when_encoded` (guard; passes before and after): headers `{"Content-Length": "5", "Content-Encoding": "gzip"}`, `FAKE_MP3` → returns `len(FAKE_MP3)`.
  - `test_non_mp3_bytes_are_rejected`: `b"<!DOCTYPE html>" + b"\x00" * MIN_TRACK_BYTES`, no headers → `MP3FetchError` whose message contains `repr(b"<!D")`.
  - `test_existing_part_is_set_aside_not_destroyed`: pre-create `t.mp3.part` = `b"OLD"`; `_stream_then(ConnectionError("reset"))` → afterwards `t.mp3.part.leftover == b"OLD"`, no `t.mp3.part`.
  - `test_existing_part_is_set_aside_on_success`: same pre-create; `FAKE_MP3` → `t.mp3` and `t.mp3.part.leftover` both present.
  - `test_existing_part_survives_html_response`: same pre-create; `text/html` answer → `t.mp3.part.leftover == b"OLD"`.
- [ ] **Step 3:** Run; expected: the new tests FAIL except the guard.
- [ ] **Step 4:** Implement per the order above; edit the two docs.
- [ ] **Step 5:** Run the whole unit suite; expected: all pass.
- [ ] **Step 6:** Commit `fix: reject non-MP3 fetches and keep existing .part files (F5, F11)`.

### Task 3: advance the hash before the fetch; per-track verified flag (F6, F18)

**Files:**
- Modify: `direct_downloader.py` (`DownloadResult`, `download_track`, `_poll_for_fresh_url`)
- Modify: `karaoke_automator.py:609-612` (log line)
- Test: `tests/unit/test_direct_downloader.py`; `tests/unit/test_missing_track_files.py` (`_direct_result` at :112, and the new log test)

**Interfaces (produces):** `DownloadResult.verified: bool = False` (after `server_label`). `_poll_for_fresh_url(...) -> tuple[str, bool]`: `(url, True)` on the label-match return; `(url, False)` on the two hash-only returns.

In `download_track`, right after the poll returns: set `self._last_hash = new_hash`, `self._last_filename = extract_filename(new_url)` (delete the two assignments after the fetch). No exception restores them (gate 1 re-review: a restore would let the retry accept the old render while the retry's own basket render stays in flight, the F7 case).

- [ ] **Step 1: Write the failing tests:**
  - `test_failed_fetch_still_advances_last_hash`: snapshot `CDN_URL_OLD`, basket ok, poll `_cdn(HASH_NEW, label="Bass")`, then 3× `ConnectionError`; `download_track(target_index=2, …, poll_interval=0.0, fetch_retry_backoff=0.0)` raises `MP3FetchError`; `dl._last_hash == HASH_NEW`.
  - `test_retry_after_fetch_challenge_needs_a_new_render`: same, but the fetch answers `text/html` + `CHALLENGE` → `BotChallengeError`; `dl._last_hash == HASH_NEW`. Then a second `download_track(target_index=2, …)` with responses basket ok, poll `_cdn(HASH_NEW, label="Bass")` (stale, not accepted), poll `_cdn("ddd0000000000001", label="Bass")`, fetch `FAKE_MP3` → succeeds with `result.url` containing `ddd0000000000001`.
  - `test_result_verified_true_on_label_match`: reuse `test_correct_label_is_accepted`'s setup; `result.verified is True`.
  - `test_result_verified_false_on_hash_only`: poll returns `CDN_URL_NEW` (filename has no `_Custom_Backing_Track` label) → `result.verified is False`, `result.server_label is None`.
  - `test_missing_track_files.py::test_unverified_result_is_logged_unverified` (caplog INFO): `_direct_result()` with `verified=False` → log has `UNVERIFIED (hash-only; server label 'Bass')`, not `verified 'Bass'`.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement. `TestStepTiming`'s monkeypatched `_poll_for_fresh_url` returns `(CDN_URL_NEW, True)`. `_direct_result()` gains `verified=True`. Log: `verified '<label>'` if `result.verified`; else `UNVERIFIED (hash-only; server label '<label>')`, or `UNVERIFIED (no server label)` when the label is None.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: advance render hash before the fetch; log verified per track (F6, F18)`.

### Task 4: wrap `requests` errors; tolerate failed polls; richer 503 (F2, F30)

**Files:**
- Modify: `direct_downloader.py` (`import requests`, `import urllib3`; new `DirectAPIRequestError`; `_begin_download_url`, `_call_basket`, `_poll_for_fresh_url`; docstrings of `BasketUpdateError` ("never reached the server, or a non-200 other than 503") and `BasketTimeoutError` ("503, or a request error after which the server may have the request"))
- Modify: `karaoke_automator.py` `_download_all_tracks_direct_api` (`except BasketTimeoutError` → `except (BasketTimeoutError, DirectAPIRequestError)`; log text "request may still render late")
- Test: `tests/unit/test_direct_downloader.py`, `tests/unit/test_basket_timeout_fallback.py`
- Docs: `docs/architecture.md` § "Reliability: the fallback chain" (diagram and text: what sends a song to the browser: 503, basket request errors other than never-sent, `DirectAPIRequestError`); `docs/architecture.md:169` (§ "Fallback: legacy Selenium": "after a basket.php 503" → point at the fallback-chain section); `CLAUDE.md:13` "after a basket.php 503" → "after a basket.php 503 or another request that may still render (`docs/architecture.md` § fallback chain)"; `docs/investigations/2026-12-19-basket-503-hypotheses.md:27-28`: note that elapsed time and body are now logged (fix 2); `docs/validation/smoke-test-recipe.md:91-92`: the `switching the rest` count now includes request errors.

**Interfaces (produces):** `class DirectAPIRequestError(RuntimeError)` — begin_download.html unreachable or non-200 (baseline snapshot, or every failed poll up to the deadline). The orchestrator sends the song's remaining tracks, starting with this one, to the browser.

Rules:
- `_call_basket`: time the `session.get`. Never-sent → `BasketUpdateError(f"basket.php unreachable: {e}")`, where never-sent is `isinstance(e, requests.ConnectTimeout)` or (`isinstance(e, requests.ConnectionError)` and `isinstance(e.args[0], urllib3.exceptions.MaxRetryError)` and `isinstance(e.args[0].reason, urllib3.exceptions.NewConnectionError)`), guarded for empty `args`. Any other `requests.RequestException` → `BasketTimeoutError(f"basket.php request failed after {elapsed:.1f}s; it may have reached the server: {e}")`. The 503 message adds `after {elapsed:.1f}s; body: {body[:200]!r}`.
- `_begin_download_url`: `requests.RequestException` → `DirectAPIRequestError`; the challenge check stays before the status check; then `r.status_code != 200` → `DirectAPIRequestError(f"begin_download.html returned {status}; body: …")`. Store the last body excerpt for the `MixGenTimeout` message.
- `_poll_for_fresh_url`: catch `DirectAPIRequestError` per poll, count it, keep the last one, continue. At the deadline, after recording `last_seen_url`'s hash: `TrackMismatchError` if a mismatch was seen; else `DirectAPIRequestError(f"{n} of {attempt} polls failed; last: {err}")` if any poll failed; else `MixGenTimeout` (add `; last response had no MP3 URL, body: …` when the last poll returned no URL).
- The baseline snapshot in `download_track` lets `DirectAPIRequestError` propagate.

- [ ] **Step 1: Write the failing tests** (import new names inside the tests or expect a collection error until Step 3):
  - `test_basket_connect_timeout_is_a_track_failure`: snapshot ok, then `requests.ConnectTimeout("x")` → `BasketUpdateError`, `not isinstance(..., BasketTimeoutError)`.
  - `test_basket_refused_is_a_track_failure`: `requests.ConnectionError(urllib3.exceptions.MaxRetryError(None, "u", urllib3.exceptions.NewConnectionError(None, "refused")))` → `BasketUpdateError`.
  - `test_basket_read_timeout_counts_as_503`: `requests.ReadTimeout("x")` → `BasketTimeoutError`.
  - `test_basket_reset_after_send_counts_as_503`: `requests.ConnectionError(urllib3.exceptions.ProtocolError("reset"))` → `BasketTimeoutError`.
  - `test_basket_503_message_has_elapsed_and_body`: 503 text `"first byte timeout"` → message contains `"s; body:"` and `first byte timeout`.
  - `test_baseline_network_error_raises_request_error`: snapshot raises `requests.ConnectionError` → `DirectAPIRequestError`.
  - `test_one_failed_poll_then_success`: snapshot ok, basket ok, poll raises `requests.ConnectionError`, poll status 500, poll `_cdn(HASH_NEW, label="Bass")`, fetch `FAKE_MP3` → succeeds.
  - `test_polls_failing_to_deadline_raise_request_error`: every poll raises `requests.ConnectionError` with `max_wait=0.0` → `DirectAPIRequestError` naming the count.
  - `test_stall_with_no_url_names_the_body`: polls return 200 `"<html>please log in</html>"`, `max_wait=0.0` → `MixGenTimeout` containing `please log in`.
  - `test_basket_timeout_fallback.py::test_request_error_moves_song_to_browser`: copy that file's existing 503 test, raise `DirectAPIRequestError` instead → the rest of the song goes to `_download_single_track`.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement; edit the four docs.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: requests errors fail one track or move the song to the browser (F2, F30)`.

### Task 5: re-run skip and end-of-run check need a usable file (F12)

**Files:**
- Modify: `karaoke_automator.py`: import `is_usable_track` and `set_aside` at module level (the test patches `karaoke_automator.is_usable_track`); `_track_file_already_exists` uses `is_usable_track` (never moves files; also feeds `_missing_track_files` and `_record_skip_due_to_cascade_abort`); new `_set_aside_unusable_track(song, track_name) -> None` — if `<folder>/<track>.mp3` exists and `is_usable_track` returned False, `set_aside` it; `OSError` propagates (the song fails, the file stays). Call it first in `_download_single_track_direct_api`, `_download_single_track` and `_attempt_track_download`.
- Test: `tests/unit/test_missing_track_files.py`, `tests/unit/test_run_outcome.py`, `tests/unit/test_song_folders.py`, `tests/unit/test_automation_workflow.py`
- Docs: `docs/architecture.md` § "End of run": "checks every expected track for a usable `<name>.mp3` (`packages/utils/track_files.py`); a junk one is set aside as `.leftover` before a download"; `docs/known-issues.md` § "Honest-reporting limits": first bullet becomes "A usable `.mp3` left by an earlier run counts as present whatever its content or key (fix 4 for key); two songs with the same name share a folder, so the second is skipped as already downloaded" (link to architecture); `docs/validation/smoke-test-recipe.md:84-85`: leftover check includes `*.leftover`; `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md` lines 58 and 77: add `-o -name '*.leftover'` and one line "a reverted `.part` is set aside as `.part.leftover` by the next fetch (fix 2)".

- [ ] **Step 1: Protect the real library.** `tests/unit/test_automation_workflow.py:298, 326, 352` call the real `_download_single_track` with the default `DOWNLOAD_FOLDER` (the primary checkout's `.env` points it at the user's library). Add a module autouse fixture: `monkeypatch.setattr(packages.configuration.config, "DOWNLOAD_FOLDER", str(tmp_path))`. Run that file; expected: pass.
- [ ] **Step 2: Write the failing tests:**
  - `test_tiny_mp3_is_not_already_downloaded`: `<track>.mp3` of 10 bytes → `_track_file_already_exists` False.
  - `test_real_track_is_skipped_on_rerun` (guard): `write_track(...)`; direct path returns True, `downloader.download_track` not called.
  - `test_direct_api_sets_aside_junk_first`: `Bass.mp3 = b"x"`; downloader mock writes nothing → `Bass.mp3.leftover == b"x"`.
  - `test_attempt_track_download_sets_aside_junk_first`: `Bass.mp3 = b"x"`; `solo_track` → False → `Bass.mp3.leftover` exists, `Bass.mp3` doesn't.
  - `test_unreadable_track_is_not_moved`: patch `karaoke_automator.is_usable_track` to raise `PermissionError` → the direct path raises `PermissionError`; `Bass.mp3` still there, no `.leftover`.
  - `test_end_of_run_lists_a_junk_mp3`: junk `Bass.mp3` registered → `_final_missing` names Bass; file not moved.
- [ ] **Step 3:** Run; expected FAIL except the guard.
- [ ] **Step 4:** Implement. Convert exactly these present-track fixtures to `write_track` (line numbers as of a009ed5; Task 3 shifts `test_missing_track_files.py` by a line or two, so match the `write_bytes(b"x")` text): `test_missing_track_files.py:49, 171`; `test_run_outcome.py:45, 70, 106, 107, 117, 279, 302`; `test_song_folders.py:323`. Change `test_run_outcome.py:76-77`'s `file_size=1` to `len(FAKE_MP3)`. Do not touch `test_audio_check.py` or `test_song_folders.py:258-259` (other code under test). Edit the four docs.
- [ ] **Step 5:** Run the whole unit suite; expected: all pass.
- [ ] **Step 6:** Commit `fix: a track counts as present only as a usable MP3 (F12)`.

### Task 6: fix 1's deferred minors 1–7

**Files:**
- Modify: `karaoke_automator.py` (`_display_failure_summary`, `run_automation`, `_retry_all_failures`)
- Modify: `packages/progress/stats_reporter.py` (`record_track_start`, `generate_final_report`)
- Test: `tests/unit/test_run_outcome.py`, `tests/unit/test_stats_reporter.py`
- Docs (minor 7): `docs/known-issues.md` § "Honest-reporting limits": "Ctrl-C and SIGTERM are ignored while the run prints its summary and while `chrome_manager.quit()` runs (up to 60 s waiting on `.crdownload` files)".

Behaviours:
1. Unclean summary: when `show_progress` printed it, log each line at INFO (file only; console handlers are WARNING, `logging_setup.py:59,78`); otherwise ERROR as today.
2. `run_automation`'s `except KeyboardInterrupt:` calls `_ignore_signals()` first.
3. Same branch: if `self._song_tracks` and `self._song_failures` are both empty, abort reason `"interrupted (Ctrl-C/SIGTERM) before any song's tracks were listed; nothing downloaded"`.
4. `_retry_all_failures` on a run-stopper: the entry being retried gets `"retry stopped (bot check)"` / `"retry stopped (browser closed)"`; `remaining_failures[position + 1:]` get the existing `"not retried (…)"`.
5. `record_track_start`'s restart branch sets `track_data['download_time'] = 0`.
6. `generate_final_report` adds `   ❌ Song failure: <reason>` under a song with `song_failure`, after its Tracks/Time/URL lines.

- [ ] **Step 0:** In `tests/unit/test_run_outcome.py`: at module top `_REAL_IGNORE_SIGNALS = karaoke_automator._ignore_signals`; autouse fixture `monkeypatch.setattr(karaoke_automator, "_ignore_signals", Mock())` (otherwise a test raising `KeyboardInterrupt` through `run_automation` sets SIG_IGN in pytest itself). `test_ignore_signals_sets_sig_ign` calls `_REAL_IGNORE_SIGNALS()` under its own `signal.signal` patch. Run the file; expected: pass.
- [ ] **Step 1: Write the failing tests:**
  - `test_printed_summary_is_not_logged_at_error` (caplog): `show_progress=True` + a song failure → no ERROR record containing `FAILED SONGS`, an INFO one does. Guard half: `show_progress=False` → the ERROR record exists.
  - `test_interrupt_ignores_signals_before_summary`: shared call list; the autouse `Mock` records into it, `_display_failure_summary` stub too; `_process_single_song` raises `KeyboardInterrupt` → ignore comes first.
  - `test_interrupt_before_first_song_says_so`: `load_songs_config` raises `KeyboardInterrupt` → `_abort_reason` contains `before any song's tracks were listed`.
  - Update `test_tier2_stops_on_a_run_stopper`: DRUMS (retried) reason starts with `retry stopped (`; BASS with `not retried (`.
  - `test_restart_then_mark_failed_adds_no_stale_time` (stats; patch `time.time`): start → success with 5 s → `record_track_start` again → `mark_track_failed` → `total_download_time == 0`.
  - `test_report_shows_song_failure`: `start_song("S", "u", 1)`; `mark_song_failed("S", "u", "re-login failed")` → report contains `Song failure: re-login failed`.
- [ ] **Step 2:** Run; expected FAIL except the guard half.
- [ ] **Step 3:** Implement; edit known-issues.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: fix 1's deferred reporting minors`.

### Task 7: decision entry and remaining docs

**Files:**
- `docs/decisions.md`: entry "2026-12-20: direct-API safety (Phase 3 fix 2)": (1) the basket error split and why (reached-server is ambiguous → browser); (2) failed `begin_download` polls tolerated to the deadline, then browser; (3) `.leftover` set-aside instead of delete/overwrite, and unreadable files never moved; (4) the 256 KiB + header floor, with its measurement: `find -L ~/Dropbox/New_Song_Tracks -name '*.mp3' -type f | wc -l` → 633; `find … -exec stat -f '%z' {} + | sort -n | sed -n 1p` → 5659670; `find … -print0 | xargs -0 -n1 sh -c 'head -c 3 "$0" | xxd -p' | sort | uniq -c` → `633 494433`; (5) a baseline-snapshot failure also sends the song to the browser (safe, needless; accepted for one rule); (6) these were the executor's calls, made after the user approved the design and not yet seen by them: the basket never-sent split (item 1), poll tolerance and browser on `DirectAPIRequestError` (2), unreadable files never moved (3), the 256 KiB floor on a fresh fetch too, and the hash advancing with no restore on a fetch challenge.
- `docs/known-issues.md` § "Honest-reporting limits": delete the "raw `requests` error … until Phase 3 fix 2" bullet.
- `CLAUDE.md` § Core facts: test count and date.
- `docs/investigations/2026-12-19-codebase-review-findings.md` § "Doc drift found": mark the items this fix resolved.
- [ ] **Step 1:** Edit; `grep -rn "nothing checks for a short read\|until Phase 3 fix 2\|returned 503\b" docs/ CLAUDE.md packages/` and fix what's stale.
- [ ] **Step 2:** Run the `doc-drift` skill over the branch diff.
- [ ] **Step 3:** Commit `docs: direct-API safety (fix 2)`.

### After the tasks (executor)

1. Gate 2: one Fable reviewer on the whole branch; fix Critical/Important.
2. **With a smoke OK from the user naming a song:** smoke in scratch-folder mode (`docs/validation/smoke-test-recipe.md`); delete this plan and the design; update the review plan's STATUS line and `HANDOFF.md`; PR; merge.
3. **Without one (user away):** keep the plan and design on the branch; push and open the PR, body listing the executor's calls first and "waits for smoke run"; do not merge. Then a separate docs-only PR to `main` (no smoke needed) updating the review plan's STATUS line and `HANDOFF.md` to "fix 2 implemented on PR #N, waits for a smoke run; don't redo it"; merge that one.
