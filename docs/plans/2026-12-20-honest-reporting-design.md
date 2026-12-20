# Design: honest end-of-run reporting (Phase 3 fix 1)

Short design, approved approach. Context: review plan
`docs/plans/2026-12-19-REVIEW_PLAN.md` § Phase 3; findings F1–F4, F13, F24,
F25 in `docs/investigations/2026-12-19-codebase-review-findings.md`.
Deleted with its implementation plan when the change lands.

## Intent

After a run, the user must be able to trust what it says. Every track that
isn't on disk as `<track>.mp3`, and every song that couldn't be processed,
is named in the summary with a reason, and the process exits non-zero.
"All tracks downloaded successfully!" appears only when that is true.

**Goals:** no false success line (F1–F4); one song's unexpected error
doesn't stop the batch (F2, user choice (a)); meaningful exit code and a
summary on Ctrl-C (F24); stats that agree with the summary (F13).
**Non-goals:** no change to how any track downloads, to which path a track
takes, or to the retry tiers' behaviour (direct-API failures stay
un-retried via the browser). No new detection of *wrong* audio (that is
F7/F8, later fixes).
**Anti-goal:** a summary that depends on each failure path remembering to
report itself (that design produced F1–F4).

## Approaches (user picked 1)

1. **Disk check at the end (picked).** The truth is the folder: every track
   of every song that reached track processing is checked for its `.mp3`.
   Failure paths only add a *reason* for the summary. Catches failure paths
   nobody has listed yet.
2. Patch every failure path into `failed_downloads`. Smallest diff, same
   fragility that caused F1–F4.
3. A per-track outcome ledger updated by every path. Precise, more
   machinery, and still needs the disk check for late reverted renames.

## Design

- **Expected tracks:** a song's `(song, tracks)` is registered *before* its
  tracks download (today it is appended only after `_download_all_tracks`
  returns), so a song that raises mid-way is still checked. `_limit_tracks`
  (`--max-tracks`) still applies.
- **Missing = no `<sanitized track name>.mp3` in the song folder**,
  whatever the code recorded. `_missing_track_files` drops its
  `_is_downloaded` filter for the end-of-run check. The per-song check that
  queues Tier 1 retries keeps today's behaviour (only tracks counted as
  downloaded; direct-API failures are not browser-retried).
- **Reasons:** each failure path records the last reason per
  `(song url, track index)` (direct-API error, cascade skip, browser
  failure, retry exception, file missing). The summary prints the track,
  song and reason; a track with no recorded reason prints "no .mp3 at end
  of run".
- **Song-level failures:** no tracks found, re-login failed, or an
  exception while processing a song: recorded in a song failure list with
  the reason; the run moves on to the next song (user choice (a)). Chrome
  gone (`InvalidSessionIdException`, `NoSuchWindowException`) still stops
  the run, and the `except Exception` blocks at `karaoke_automator.py:607`
  and `:767` re-raise those two instead of treating them as a failed track
  (F25). An unsolved Fastly CAPTCHA (`BotChallengeError`) also stops the
  run, as today (user decision 2026-12-20, gate 1 review). Remaining songs
  are then listed as "not attempted".
- **Retry queue (F4):** an entry leaves `failed_downloads` only when its
  retry succeeds.
- **Summary:** success line only if no missing tracks, no song failures
  and the end-of-run check itself ran; otherwise the list. Printed on every
  exit path once songs are reached: normal end, run abort, Ctrl-C/SIGTERM
  (exact rules: the implementation plan, Tasks 2–3 and 5).
- **Exit code (F24):** 0 only when the summary is clean; 1 otherwise; 130
  on Ctrl-C/SIGTERM (after printing the summary for songs reached so far).
- **Stats (F13):** one entry per track per song. A repeat
  `record_track_start` reuses the entry instead of adding an "attempted";
  a later completion overwrites the status and moves the counters. Song
  status is computed at report time, so Tier 2 results count. Tracks the
  disk check finds missing are marked failed in the stats, so stats and
  summary agree. Cascade-skipped tracks get a stats entry.

## Left to the builder

Names and data shapes; how the signal handler reaches the summary (e.g.
raise `KeyboardInterrupt` from the handler and catch it in `__main__`);
test layout (TDD, mocked driver/downloader as in `tests/unit/`).
Verification: unit tests, `--help` exits 0, one live smoke run (plan §
Merging rule), plus a forced-failure check offline (the plan's Verification says how).
