# Direct-API safety (Phase 3 fix 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A direct-API track counts as downloaded only when a real MP3 of the requested track is on disk; the downloader never destroys an earlier file; a network error fails one track, not the song or run; plus fix 1's seven deferred minors.

**Architecture:** A new pure module `packages/utils/track_files.py` holds the "is this a usable track file" test and the set-aside helper. `direct_downloader.py` validates what it fetches, wraps `requests` errors, and reports per-track verification. `karaoke_automator.py` uses the shared test for re-run skips and the end-of-run check, and sets unusable files aside before downloading. `stats_reporter.py` gets two small fixes.

**Tech Stack:** Python 3.14, `requests`, pytest with `unittest.mock`.

**Spec:** [`2026-12-20-direct-api-safety-design.md`](2026-12-20-direct-api-safety-design.md) (decisions 1–7, with the reasons for each choice; read it first). Findings: `docs/investigations/2026-12-19-codebase-review-findings.md` (F2, F5, F6, F11, F12, F18, F30). Minors: `docs/handoff-2026-12-20-0119.md` § "Deferred minors".

## Global Constraints

- Work in the worktree `.claude/worktrees/fix2-direct-api-safety`, branch `feature/fix2-direct-api-safety`.
- Tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q` from the worktree root (puts the worktree's `packages/` first). Baseline: 521 passed, 11 deselected.
- Lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>`; no new errors versus `main`.
- Run test commands with output redirected to a file, then read it; never pipe into `tail`/`head`. `$SCRATCH` below is the session scratchpad directory; `…/bin/python` is `/Users/victorbrilon/Code/kv-downloader/bin/python`.
- `MIN_TRACK_BYTES = 256 * 1024`. Set-aside suffix: `.leftover`, then `.leftover.1`, `.leftover.2`, …
- The floor is measured, not guessed: all 633 library tracks are ≥ 3 MB and 400 of 400 sampled start with `ID3` (2026-12-20, `find ~/Dropbox/New_Song_Tracks -name '*.mp3'`). The same floor applies to a fresh fetch (Task 2), so a short body without `Content-Length` can't pass as a track.
- MP3 header: bytes start with `b"ID3"`, or `b[0] == 0xFF and b[1] & 0xE0 == 0xE0`.
- No live run in this plan; the smoke run is the executor's last step, with the user's OK naming a song (`docs/validation/smoke-test-recipe.md`).

## Review Focus

1. A re-run over a library whose tracks were all downloaded earlier must skip every one of them (none falls below the floor or lacks a header). Pinned by Task 1's `test_real_shaped_track_is_usable` and Task 5's skip test.
2. A browser retry of a track whose junk `.mp3` was set aside must land as `<track>.mp3` (the rename isn't blocked). Pinned by Task 5's `test_attempt_track_download_sets_aside_junk_first`.
3. A transient network blip on `begin_download.html` must fail one track (Task 4's `test_begin_download_network_error_is_a_track_failure`), and after a failed fetch the next track must be judged against the render that was accepted (Task 3's `test_failed_fetch_still_advances_last_hash`).
4. A CDN answer that is a Fastly challenge page must raise `BotChallengeError` at once, not burn three retries. The orchestrator then handles it like any mid-song challenge (`_download_track_direct_api_clearing_challenge`: reload, retry once, then browser for the rest of the run; unchanged by this plan). Pinned by Task 2's `test_challenge_page_raises_bot_challenge`.
5. Two leftovers for the same track (a second revert) must both survive. Pinned by Task 1's `test_set_aside_never_overwrites`.

---

### Task 1: `track_files` module

**Files:**
- Create: `packages/utils/track_files.py`
- Test: `tests/unit/test_track_files.py`
- Modify: `tests/automator_helpers.py` (add `FAKE_MP3` and `write_track`)

**Interfaces:**
- Produces:
  - `MIN_TRACK_BYTES: int = 262144`
  - `has_mp3_header(head: bytes) -> bool`
  - `is_usable_track(path: Path) -> bool` — exists, is a file, `st_size >= MIN_TRACK_BYTES`, first 3 bytes pass `has_mp3_header`. Never raises (an `OSError` → `False`).
  - `set_aside(path: Path) -> Path` — renames `path` to the first free name of `path.name + ".leftover"`, `+ ".leftover.1"`, … in the same folder; returns the new path. Logs a WARNING with old name, new name and size in bytes.
  - In `tests/automator_helpers.py`: `FAKE_MP3: bytes = b"ID3" + b"\x00" * (MIN_TRACK_BYTES)` and `write_track(path: Path) -> Path` that writes `FAKE_MP3` and returns `path`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_track_files.py`:
  - `test_id3_and_frame_sync_are_headers`: `has_mp3_header(b"ID3\x04")`, `has_mp3_header(b"\xff\xfb\x90")`, `has_mp3_header(b"\xff\xe0\x00")` are True; `b""`, `b"<!D"`, `b"\xff\x1f\x00"`, `b"mp3"` are False.
  - `test_real_shaped_track_is_usable`: a file of `b"ID3" + 3_000_000` bytes → True.
  - `test_small_file_is_not_usable`: `b"ID3" + b"\x00" * 1000` → False.
  - `test_junk_header_is_not_usable`: `b"<html>" + b"\x00" * MIN_TRACK_BYTES` → False.
  - `test_missing_and_directory_are_not_usable`: missing path → False; a directory → False.
  - `test_set_aside_renames_and_logs` (caplog): `X.mp3` → returns `X.mp3.leftover`, original gone, content intact, WARNING mentions both names and the size.
  - `test_set_aside_never_overwrites`: with `X.mp3.leftover` and `X.mp3.leftover.1` present, a third `X.mp3` goes to `X.mp3.leftover.2`; the first two keep their bytes.
- [ ] **Step 2:** Run `…/bin/python -m pytest tests/unit/test_track_files.py -q > $SCRATCH/t1.txt 2>&1`; expected: collection error / ImportError.
- [ ] **Step 3:** Implement the module and the two helpers in `tests/automator_helpers.py`.
- [ ] **Step 4:** Rerun; expected: 7 passed.
- [ ] **Step 5:** Commit `feat: usable-track check and set-aside helper (fix 2)`.

### Task 2: validate the fetched MP3 and keep any existing `.part` (F5, F11)

**Files:**
- Modify: `packages/download_management/direct_api/direct_downloader.py` (`_fetch_mp3`, `MP3FetchError` docstring)
- Test: `tests/unit/test_direct_downloader.py`

**Interfaces:**
- Consumes: `has_mp3_header`, `set_aside` (Task 1); `is_challenge_html`, `BotChallengeError` (`packages/utils/bot_challenge.py`, already imported).
- Produces: `_fetch_mp3(url, dest) -> int` unchanged in signature; now raises `MP3FetchError` for junk (including a body shorter than `MIN_TRACK_BYTES`) and `BotChallengeError` for a challenge page. `BotChallengeError` must pass straight through `_fetch_mp3_with_retry` (it only catches `MP3FetchError`) and through `_fetch_mp3`'s own `except Exception` wrapper (add `except BotChallengeError: raise` before it).

Order inside `_fetch_mp3` after the status check: (1) if `Content-Type` header contains `text/html`: if `is_challenge_html(r.text)` raise `BotChallengeError("MP3 fetch returned a Fastly bot challenge")`, else raise `MP3FetchError` naming the content type; (2) if `part` exists, `set_aside(part)`; (3) stream to `part` as today; (4) before `os.replace`: size 0 → `MP3FetchError("empty body")`; `Content-Length` present, no `Content-Encoding`, and `int(Content-Length) != size` → `MP3FetchError` with both numbers; size < `MIN_TRACK_BYTES` → `MP3FetchError`; first 3 bytes of `part` fail `has_mp3_header` → `MP3FetchError` with their repr. The existing `finally: part.unlink(missing_ok=True)` stays (it now only ever removes our own temp).

- [ ] **Step 1: Update fixtures first.** In `_mock_response`, set `r.headers = headers or {}` (new `headers=None` param). Import `FAKE_MP3` from `tests.automator_helpers` (Task 1) and replace every `content=b"mp3…"` fixture (`grep -n 'content=b"mp3' tests/unit/test_direct_downloader.py`) and `test_download_track_full_flow`'s bytes with it (one constant for all fake tracks). In `TestAtomicMp3Write.test_success_leaves_only_dest` assert the return equals `len(FAKE_MP3)`; in `_stream_then` yield `FAKE_MP3[:10]` first. Run the file: all existing tests pass.
- [ ] **Step 2: Write the failing tests** (new class `TestFetchedBodyIsAnMp3`, calling `_fetch_mp3` directly like `TestAtomicMp3Write`):
  - `test_empty_body_is_rejected`: content `b""` → `MP3FetchError`; `tmp_path` empty afterwards.
  - `test_html_content_type_is_rejected`: headers `{"Content-Type": "text/html; charset=utf-8"}`, text `"<html>login</html>"` → `MP3FetchError`; no `dest`.
  - `test_challenge_page_raises_bot_challenge`: same header, text = `CHALLENGE_HTML` from `tests/unit/test_bot_challenge.py` (or a string containing `/_fs-ch-`, the marker `is_challenge_html` looks for) → `BotChallengeError`; and via `_fetch_mp3_with_retry(..., max_attempts=3, backoff=0)` `session.get` is called once.
  - `test_short_read_against_content_length_is_rejected`: headers `{"Content-Length": "999999"}`, content `FAKE_MP3` → `MP3FetchError` whose message has `999999` and the real size.
  - `test_short_body_without_content_length_is_rejected`: content `FAKE_MP3[:1000]` → `MP3FetchError`.
  - `test_content_length_ignored_when_encoded`: headers `{"Content-Length": "5", "Content-Encoding": "gzip"}`, content `FAKE_MP3` → succeeds.
  - `test_non_mp3_bytes_are_rejected`: content `b"<!DOCTYPE html>…"` with no headers → `MP3FetchError`.
  - `test_existing_part_is_set_aside_not_destroyed`: pre-create `t.mp3.part` with `b"OLD"`; fetch fails (`_stream_then(ConnectionError)`); afterwards `t.mp3.part.leftover` holds `b"OLD"` and no `t.mp3.part` exists.
  - `test_existing_part_is_set_aside_on_success`: same pre-create; successful fetch → `t.mp3` and `t.mp3.part.leftover` both present.
- [ ] **Step 3:** Run; expected: the new tests FAIL.
- [ ] **Step 4:** Implement per the order above.
- [ ] **Step 5:** Run `tests/unit/test_direct_downloader.py`; expected: all pass.
- [ ] **Step 6:** Commit `fix: reject non-MP3 fetches and keep existing .part files (F5, F11)`.

### Task 3: advance the hash before the fetch; per-track verified flag (F6, F18)

**Files:**
- Modify: `direct_downloader.py` (`DownloadResult`, `download_track`, `_poll_for_fresh_url`)
- Modify: `karaoke_automator.py:609-612` (log line)
- Test: `tests/unit/test_direct_downloader.py`, `tests/unit/test_missing_track_files.py` (its `_direct_result` mock)

**Interfaces:**
- Produces: `DownloadResult.verified: bool = False` (new field, after `server_label`). `_poll_for_fresh_url(...) -> tuple[str, bool]` — `(url, True)` on the label-match return, `(url, False)` on both hash-only returns.

- [ ] **Step 1: Write the failing tests:**
  - `test_failed_fetch_still_advances_last_hash`: track 1's poll returns `_cdn(HASH_NEW, label="Bass")` for `target_index=2`, fetch fails 3× (`MP3FetchError`); assert `dl._last_hash == HASH_NEW` after the raise.
  - `test_result_verified_true_on_label_match`: reuse `test_correct_label_is_accepted`'s setup; `result.verified is True`.
  - `test_result_verified_false_on_hash_only`: CDN URL without label (`CDN_URL_NEW`, whose filename carries no `_Custom_Backing_Track` label) → `result.verified is False` and `result.server_label is None`.
  - In `test_missing_track_files.py`/`test_run_outcome.py` (wherever `_direct_result` lives): `test_unverified_result_is_logged_unverified` (caplog INFO): result `Mock(verified=False, server_label="Bass", …)` → log has `UNVERIFIED (hash-only; server label 'Bass')` and not `verified 'Bass'`.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement: in `download_track` set `self._last_hash = new_hash` and `self._last_filename = extract_filename(new_url)` right after the poll returns (delete the two lines after the fetch); unpack the tuple; pass `verified=` into `DownloadResult`. Update `TestStepTiming`'s monkeypatched `_poll_for_fresh_url` to return `(CDN_URL_NEW, True)`. Log line: `verified '<label>'` when `result.verified`, else `UNVERIFIED (hash-only; server label '<label>')`, or `UNVERIFIED (no server label)` when the label is None. Add `verified=True` to the existing `_direct_result()` mock.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: advance render hash before the fetch; log verified per track (F6, F18)`.

### Task 4: wrap `requests` errors; check begin_download status; richer 503 (F2, F30)

**Files:**
- Modify: `direct_downloader.py` (`_begin_download_url`, `_call_basket`, new `DirectAPIRequestError`)
- Modify: `karaoke_automator.py` (`_download_single_track_direct_api`'s import and `except` tuple, line ~585 and ~642)
- Test: `tests/unit/test_direct_downloader.py`, `tests/unit/test_run_outcome.py`

**Interfaces:**
- Produces: `class DirectAPIRequestError(RuntimeError)` — "begin_download.html failed (network error or non-200)". Caught by the per-track handler alongside `BasketUpdateError, MixGenTimeout, MP3FetchError, InvalidPositionError`.

Rules: `_call_basket` wraps `self.session.get` — `requests.ConnectTimeout` → `BasketUpdateError(f"basket.php unreachable: {e}")`; any other `requests.RequestException` → `BasketTimeoutError(f"basket.php request failed after {elapsed:.1f}s (may have reached the server): {e}")`. The existing 503 branch's message adds `after {elapsed:.1f}s; body: {body[:200]!r}`. `_begin_download_url` wraps `self.session.get` — `requests.RequestException` → `DirectAPIRequestError`; `r.status_code != 200` → `DirectAPIRequestError(f"begin_download.html returned {status}; body: …")`. The challenge check stays first (a challenge is a 200).

- [ ] **Step 1: Write the failing tests:**
  - `test_basket_connect_timeout_is_a_track_failure`: `session.get.side_effect` = baseline begin_download, then `requests.ConnectTimeout("x")` → `BasketUpdateError` and not `BasketTimeoutError` (they are siblings today; catch `ConnectTimeout` before `RequestException`).
  - `test_basket_read_timeout_counts_as_503`: … `requests.ReadTimeout("x")` → `BasketTimeoutError`.
  - `test_basket_connection_reset_counts_as_503`: … `requests.ConnectionError("reset")` → `BasketTimeoutError`.
  - `test_basket_503_message_has_elapsed_and_body`: 503 with text `"first byte timeout"` → message contains `"s;"` elapsed marker and `first byte timeout`.
  - `test_begin_download_network_error_is_a_track_failure`: baseline begin_download raises `requests.ConnectionError` → `DirectAPIRequestError`; and `issubclass(DirectAPIRequestError, BasketTimeoutError)` is False.
  - `test_begin_download_non_200_is_a_track_failure`: poll response status 500 → `DirectAPIRequestError` with `500` in the message.
  - In `test_run_outcome.py`: `test_direct_api_request_error_fails_only_the_track`: `downloader.download_track.side_effect = DirectAPIRequestError("x")` → `_download_single_track_direct_api` returns False and `_track_reasons[(SONG["url"], BASS["index"])]` contains `x`.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement. `import requests` in `direct_downloader.py`.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: requests errors fail one track; 503 counts reach-server cases (F2, F30)`.

### Task 5: re-run skip and end-of-run check need a usable file (F12)

**Files:**
- Modify: `karaoke_automator.py` (`_track_file_already_exists` → uses `is_usable_track`; new `_set_aside_unusable_track(song, track_name) -> None`; calls at the top of `_download_single_track_direct_api`, `_download_single_track` and `_attempt_track_download`, before the skip check where there is one)
- Test: `tests/unit/test_missing_track_files.py`, `tests/unit/test_run_outcome.py`; update every test that fakes a present track with `write_bytes(b"x")`/`touch()` to use `write_track` (grep `\.mp3"\)\.\(write_bytes\|touch\)` in `tests/unit/`).

**Interfaces:**
- Consumes: `is_usable_track`, `set_aside` (Task 1); `write_track` (Task 1 helper).
- `_track_file_already_exists(song, track_name) -> bool` keeps its name and signature; it never moves files (it also feeds `_missing_track_files`). `_set_aside_unusable_track` moves `<folder>/<track>.mp3` aside only if it exists and is not usable.

- [ ] **Step 1: Write the failing tests:**
  - `test_tiny_mp3_is_not_already_downloaded`: `<track>.mp3` of 10 bytes → `_track_file_already_exists` False.
  - `test_real_track_is_skipped_on_rerun`: `write_track(...)`; direct-API path returns True without calling `downloader.download_track`.
  - `test_direct_api_sets_aside_junk_first`: junk `Bass.mp3` (b"x"); downloader writes nothing; after the call `Bass.mp3.leftover` exists with b"x".
  - `test_attempt_track_download_sets_aside_junk_first`: junk `Bass.mp3`; `solo_track` → False (no download); `Bass.mp3.leftover` exists, `Bass.mp3` doesn't.
  - `test_end_of_run_lists_a_junk_mp3`: junk `Bass.mp3` registered as expected → `_final_missing` names Bass; the file is not moved.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement; convert the existing fake-track fixtures.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: a track counts as present only as a usable MP3 (F12)`.

### Task 6: fix 1's deferred minors 1–6

**Files:**
- Modify: `karaoke_automator.py` (`_display_failure_summary`, `run_automation`, `_retry_all_failures`)
- Modify: `packages/progress/stats_reporter.py` (`record_track_start`, `generate_final_report`)
- Test: `tests/unit/test_run_outcome.py`, `tests/unit/test_stats_reporter.py`

Behaviours:
1. Unclean summary: when `show_progress` printed the lines, log each at INFO (file only); otherwise at ERROR as today.
2. `run_automation`'s `except KeyboardInterrupt:` calls `_ignore_signals()` first.
3. Same branch: if `self._song_tracks` and `self._song_failures` are both empty, the abort reason is `"interrupted (Ctrl-C/SIGTERM) before the first song; nothing attempted"`.
4. `_retry_all_failures` on a run-stopper: the entry being retried gets `"retry stopped (bot check)"` / `"retry stopped (browser closed)"`; `remaining_failures[position + 1:]` get the existing `"not retried (…)"` notes.
5. `record_track_start`'s restart branch sets `track_data['download_time'] = 0`.
6. `generate_final_report` adds `   ❌ Song failure: <reason>` under a song whose `song_failure` is set.

- [ ] **Step 0:** In `tests/unit/test_run_outcome.py` add an autouse fixture that patches `karaoke_automator._ignore_signals` with a `Mock`: once behaviour 2 lands, every test that raises `KeyboardInterrupt` through `run_automation` would otherwise set SIGINT/SIGTERM to `SIG_IGN` in the pytest process itself. (`test_ignore_signals_sets_sig_ign` calls the real function under its own `signal.signal` patch; give it the original via `ka.__dict__` captured at import, or move it to a module without the autouse fixture.)
- [ ] **Step 1: Write the failing tests:**
  - `test_printed_summary_is_not_logged_at_error` (caplog): `show_progress=True`, a song failure → no ERROR record with the `FAILED SONGS` line; an INFO one exists. With `show_progress=False` → the ERROR record exists.
  - `test_interrupt_ignores_signals_before_summary`: patch `karaoke_automator._ignore_signals`; KeyboardInterrupt from `_process_single_song` → called before `_display_failure_summary` (record order with a shared list).
  - `test_interrupt_before_first_song_says_so`: KeyboardInterrupt from `load_songs_config` → `_abort_reason` contains `before the first song`.
  - Update `test_tier2_stops_on_a_run_stopper`: DRUMS (retried) reason starts with `retry stopped (`; BASS starts with `not retried (`.
  - `test_restart_then_mark_failed_adds_no_stale_time` (stats): start, complete success (sets download_time > 0 via patched `time.time`), `record_track_start` again, `mark_track_failed` → `total_download_time == 0`.
  - `test_report_shows_song_failure`: `mark_song_failed(...,"re-login failed")` → report contains `Song failure: re-login failed`.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the whole unit suite; expected: all pass.
- [ ] **Step 5:** Commit `fix: fix 1's deferred reporting minors`.

### Task 7: docs (minor 7, drift, decision, known issues)

**Files:**
- Modify: `docs/known-issues.md` § "Honest-reporting limits": delete the "raw `requests` error … until Phase 3 fix 2" bullet; reword the "A `.mp3` left by an earlier run counts as present" bullet to "counts as present when it is a usable MP3 (≥ 256 KiB, MP3 header); an unusable one is set aside as `.leftover` and downloaded again"; add "Two songs with the same name (title) in different runs share a folder, so the second is skipped as already downloaded" (F12, fix order 7); add minor 7: "Ctrl-C and SIGTERM are ignored while `chrome_manager.quit()` runs (up to 60 s, it waits on `.crdownload` files)".
- Modify: `docs/architecture.md` § direct-API module table (`direct_downloader.py` row: MP3 validation, `.part` set-aside, `DirectAPIRequestError`) and the fallback-chain diagram (add `DirectAPIRequestError`; `BasketTimeoutError` includes `requests` errors other than connect timeout).
- Modify: `docs/decisions.md`: new entry "2026-12-20: direct-API safety (Phase 3 fix 2)" — the `basket.php` error split and why; `.leftover` set-aside instead of delete/overwrite; the 256 KiB + header floor with its measurement.
- Modify: `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`: one line that a reverted `.part` is now set aside as `.part.leftover` by the next fetch (find command in § "After any run" should include `*.leftover`).
- Modify: `CLAUDE.md` § Core facts test count (the new total, dated).
- Run the `doc-drift` skill on the branch's code changes.

- [ ] **Step 1:** Make the edits.
- [ ] **Step 2:** `grep -rn "\.part\b\|leftover\|label_verified\|verified '" docs/ README.md CLAUDE.md` and fix stale claims.
- [ ] **Step 3:** Commit `docs: direct-API safety (fix 2)`.

### After the tasks (executor)

Gate 2 (one Fable reviewer on the whole branch); smoke one song live in scratch-folder mode with the user's OK naming the song; delete this plan and the design doc; update the review plan's STATUS line; PR; merge. **No smoke OK yet (user away):** open the PR, do not merge, and say in the PR and the STATUS line that it waits for the smoke run (decision 2026-12-19 #1).
