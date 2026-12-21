# Known Issues

Open, deferred, or "WONTFIX-for-now" issues. Each entry has:

- **Severity** — how much it actually hurts.
- **Source** — where the issue was first written down (postmortem,
  user report, etc.).
- **Fix sketch** — enough detail that a future session can pick it
  up without re-doing the analysis.

Resolved entries should be **deleted**, not marked done — git history
is the audit trail. (Add a final summary to the relevant postmortem
or commit message before deleting.)

---

## Finished tracks can revert to temp names

**Severity:** Low–Medium. No audio is lost (5 of 58 tracks on 2026-12-19).
Since 2026-12-19 a run detects it: a track counted as downloaded without
its `.mp3` is retried (`_queue_missing_track_files`), and the end-of-run
check names every expected track still without its `.mp3`
(`_flag_missing_track_files`; `docs/architecture.md` § "End of run").

**Source:** `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
(evidence, the recovery used, and why Dropbox is suspected but not proven).

**Gaps in the detection:**
- A rename reverted after the end-of-run check (seen up to ~40 s after the
  download) is still missed.
- The leftover `.part`/`.crdownload` stays in the folder after a successful
  retry, set aside as `.leftover` (never deleted; the `.crdownload` at the
  next song start since fix 3).
- The legacy path names files `track_name.replace('_', ' ')` with spaces
  collapsed (`FileManager.clean_downloaded_filename`), while the check (like the re-run skip)
  expects the sanitized name verbatim. A track whose name has `_`, `<>:"/\|?*`
  or double spaces would be flagged missing after every legacy download. No
  current track names do.

**Prevention, still open:** if `fs_usage` confirms Dropbox, write direct-API
`.part` files to a staging dir outside the synced folder, then move the
finished file in (a copy, since it crosses volumes, so Dropbox never sees a
rename). The browser path would need Chrome's download dir pointed at
staging too.

## Honest-reporting limits

**Severity:** Low. Cases the end-of-run summary
(`docs/architecture.md` § "End of run") still can't see or words loosely.

**Source:** gate 1 review of the Phase 3 fix 1 plan, 2026-12-20
(`docs/decisions.md`, "honest end-of-run reporting").

- A usable `.mp3` left by an earlier run counts as present whatever its
  content (`docs/architecture.md` § "End of run"). A changed `key` downloads
  into its own `<name> (+N)` folder (fix 4), but two songs with the same
  `name` and key share a folder, so the second is skipped as already
  downloaded.
- Never expected, so never listed: a track that `discover_tracks` drops on
  an element error (`track_manager.py:151-153`), and a `songs.yaml` entry
  the config manager rejects (`config_manager.py:96-97`).
- Two tracks with the same sanitized name share one file, so the second is
  reported present: the one case here that still prints the success line.
- A browser download renamed to `<track>.mp3` and then failing (validation
  or tracking raised) is present on disk but failed in the stats.
- A dead Chrome seen by `is_logged_in` reads "re-login failed" per song
  (`@validation_safe` catches every exception), and a dead chromedriver
  reads "unexpected error" per song, instead of stopping the run. Both end
  unclean.
- Ctrl-C and SIGTERM are ignored from the first Ctrl-C until cleanup ends:
  while the summary prints and while `chrome_manager.quit()` runs (up to
  60 s waiting on a `.crdownload` written in the last 30 s in the last
  browser download's folder; a track that reverted within 30 s of exit
  holds it until 30 s old).
- After Ctrl-C during a browser download, exit can lag up to
  `DOWNLOAD_MAX_WAIT` (90 s): the completion monitor thread is non-daemon.

## Direct-API safety limits (fix 2)

**Severity:** Low.

**Source:** gate 2 review of Phase 3 fix 2, 2026-12-20
(`docs/decisions.md`, "2026-12-20: direct-API safety").

**Fix sketch:** list set-aside paths in the end-of-run summary; apply the
basket.php never-sent test to begin_download errors so a dead network fails
the track instead.

- `.leftover` files (set-aside junk `.mp3`, a kept `.part`, or a `.crdownload`
  set aside at song start) are only
  logged, as a WARNING mid-run that the progress display can scroll away;
  the summary doesn't list them. They pile up one per run for a track that
  keeps downloading junk. Check with the `find` in
  `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`.
- After a bot check on the MP3 fetch, the retry can't succeed for a track
  whose server label names no known track (hash-only fallback): the same
  filename never counts as fresh, so it ends as `MixGenTimeout` after 25 s.
  Needs label drift and a CDN challenge together; neither seen.
- With the network down mid-song, polls failing to the deadline (or a failed
  baseline snapshot) send the rest of the song to the browser, the slowest
  route, rather than failing fast into the cascade abort.

## Mixer state limits (fix 4)

**Severity:** Low.

**Source:** gate 1 review of Phase 3 fix 4, 2026-12-20
(`docs/decisions.md`, "2026-12-20: mixer state after reload").

**Fix sketch:** compare URLs normalised (scheme, host, path) instead of as
strings in the navigate-if-needed helpers; probe one song without a click
track if one turns up.

- A song URL that never equals `driver.current_url` (a redirect or URL
  normalisation; never seen) makes every helper reload the page. The key
  survives a reload (`docs/site-flow/2026-05-09-mixer-state-capture.md`
  § "Live check, fix 4"); if the intro count doesn't, a page whose intro
  count defaults to off fails each browser track loudly. The `❌ key or intro count still wrong` line logs
  both URLs.
- A page without the intro-count checkbox: the browser check skips the
  intro count, and the direct path still sends `precount=1`; what the
  server renders for such a song is unknown (none seen).
- The retry tiers record their own reason ("browser retry failed"); the
  `🎛️ mixer state` log lines name the cause.
- The same song URL at two keys in one run is unsupported: per-run state
  (`_downloaded`, failure reasons, Tier 1 retries) is keyed by URL and the
  stats by song name, so the two entries mix. Run them separately.
- Songs with a `key` other than 0 download only through the browser
  (slower per track) until a direct-API render at a changed key is
  verified: run one keyed song with the key gate lifted in a scratch
  folder and check the pitch by ear.
- When the site remembered a different key for a key-0 song, setup clicks
  the key back to 0, and direct-API capture ~1.5 s later fails with
  `mixer.tracks contained N entries with unparseable src_id` (smoke run B,
  2026-12-20, *Fortunate Son* remembered at +2). That song then uses the
  browser: safe, slower. Likely cause, not confirmed: the page is still
  reloading the re-pitched audio, and the track URLs don't match
  `/<N>.mp3` yet. Next step: log the first bad URL, path only (no query
  string), and wait for the URLs to settle after a key change.

## Browser file-identity limits (Phase 4 step 1)

**Severity:** Low to medium.

**Source:** Phase 4 step 1 gate 1 review, 2026-12-20 (`docs/decisions.md`,
"2026-12-20: browser path file identity").

- **Render shift.** The filename proves which track was requested, not the
  audio (`docs/site-flow/download-filename-format.md`). If a browser track
  fails while its render is still in flight (dialog never opened,
  "Download not detected" after ~60 s, or the 90 s monitor timeout), the
  next track is clicked with that render pending. Should the site then
  shift audio as basket.php did on 2026-10-13, the next file has the right
  name and the wrong audio, and is saved. Not observed on the browser path.
  **Fix sketch** (Phase 4 step 2): after such a failure, wait a bounded
  time for the late file before the next click.
- **Strays.** A file naming another track, or a second copy, stays in the
  song folder under its raw name until the user deletes it. While one is
  there, start detection returns at once for later tracks (see "Also
  legacy-only (fix 6)" below; F33, step 2); the monitor still gates.
- **A `-N` that isn't a key.** The site writes key −1 as `-1` (seen live,
  2026-12-20), so `-N` is read as a key. Should anything ever append a
  `-N` counter instead (old fixtures show `(Custom_Backing_Track-1)`,
  origin unknown), a correct key-0 file would fail with
  `key suffix -1, expected +0`. Not seen.
- **Ambiguous track names** (two tracks whose names fold to the same text,
  or a label contained in two names): the file can't be identified and the
  track fails. Not seen on any song.

## First browser download click can get no dialog

**Severity:** Low (costs ~60 s and one retry). Seen in 2 of 4 browser smoke
runs on 2026-12-20, both times on the song's first track, before and after
Phase 4 step 1 (`docs/validation/2026-12-20-phase4-step1-smoke.md`).

The first click produces no download dialog within 30 s and no file within
the next 30 s; the track fails, and the Tier 1 retry downloads it
correctly. No late file arrived, so no render was left in flight. Cause
unknown (the page may not be ready on the first click). Look at it with
Phase 4 step 2 (timeouts).

## Slow direct-API MP3 transfers (5–8 min)

**Severity:** Low–Medium. Costs time, not data: on 2026-10-13 three of
~65 tracks took 317 s, 481 s and 353 s, with no retries and complete,
label-verified files.

**Source:** `docs/investigations/2026-10-13-legacy-download-external-volume.md`
§ "Also found".

**What we know:** the render wait is capped at 25 s and no retries or 503s
were logged, so the time was most likely the CDN transfer — `_fetch_mp3`'s
`timeout=180` is per-read, so a slow trickle never trips it. Not proven:
step timing (`basket/render/transfer` on each `✅ direct-API` line) was only
added afterwards (PR #5).

**Fix sketch:** once a slow line confirms `transfer` dominates, add a total
deadline (e.g. 60 s) to the streaming loop in `_fetch_mp3` that raises
`MP3FetchError` so `_fetch_mp3_with_retry` reconnects. (A short read against
`Content-Length` is already rejected, since fix 2.)

---

## Legacy Selenium fallback timeouts unbounded

**Severity:** Medium (raised 2026-10-13). The legacy path used to be
rare (only on `capture_session` failure), but the automator now
switches the **rest of a run** to it whenever Fastly blocks the
direct-API path (see `docs/site-flow/2026-10-13-fastly-bot-challenge.md`),
which happens once the ~1 h clearance expires. High blast-radius when
it triggers — can hang for many minutes per song.

**Source:** `docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`
§ "Known gap (not fixed in 2026-05-09 commits)".

**The gap:** When `capture_session` fails for a whole song, the
orchestrator (`karaoke_automator.py _download_all_tracks_direct_api`)
falls through to legacy `_download_single_track` for every track in
that song. The bounded-timeout fix from commit `4ab435b` covered
ONLY the direct-API path. Legacy uses:

- `DOWNLOAD_MAX_WAIT = 90` (seconds, in `packages/configuration/config.py`)
- `_wait_for_download_readiness(max_wait=60)` in `download_manager.py`
- `_monitor_download_completion` polls until `DOWNLOAD_MAX_WAIT` elapses
- `_retry_song_failures` and `_retry_all_failures` add another two
  rounds on top

Worst case: N tracks × ~90s × 3 retry tiers = many minutes per song.

**Fix sketch:**

1. Drop `DOWNLOAD_MAX_WAIT` from 90 → 30 in
   `packages/configuration/config.py` (matches stated user budget of
   ~30s per track).
2. Drop `_wait_for_download_readiness` default from 60 → 25 in
   `download_manager.py`.
3. Add cascade-abort to legacy whole-song fallback in
   `_download_all_tracks_direct_api` (the `except CaptureError:`
   branch) — mirror the direct-API logic: track consecutive failures,
   abort the song after 2.
4. Consider removing `_retry_all_failures` (Tier 2 retry) entirely
   for direct-API failures, since the same server-state issue affects
   both paths.

**Why deferred:** capture rarely fails in practice. Documented because
when it DOES fail, the user experience is bad (silent multi-minute
hang). Pick this up the next time someone hits a slow run.

**Also legacy-only (fix 6):** if Chrome's download path can't be set
(`set_download_path` fails; the caller logs a warning and goes on), a
download lands in the library root, which `quit()` doesn't watch since
fix 3, so exit can close Chrome on it. The caller's log line "will be moved
automatically" (`download_manager.py` `_setup_file_management`) is false:
no code moves it. And a browser track that reverts to `.crdownload`
mid-song (after the song-start set-aside) still trips "Found existing
download file" in `FileManager.wait_for_download_to_start` on its retry.

---

## Leftovers from the Phase 2 deletions

**Severity:** Low. Dead or write-only code; no run-time effect.

**Source:** `docs/plans/2026-12-19-REVIEW_PLAN.md` § Phase 2 (the deletion
PR kept these because the inventory didn't approve them;
`docs/investigations/2026-12-19-dead-code-inventory.md` § 3).

- The `sample_session_data` and `expired_session_data` fixtures
  (`tests/conftest.py`), their demo tests and their section in
  `tests/SHARED_FIXTURES_GUIDE.md` model the pickled login data that the
  code no longer writes. They are test-only and were outside the approval
  that removed it.
- `download_manager.py` has 3 bare `except:` left (was 5), all in
  `_check_and_handle_inline_popups`. Note for the Phase 3 concern-4 brief.
- Live-marked tests (`tests/integration/test_download_fix.py`,
  `tests/integration/test_end_to_end_comprehensive.py`,
  `tests/unit/test_song_folders.py::test_song_folder_creation`) used to
  pass `cleanup_existing=True`, which emptied the song folder first. Now
  a file left from an earlier run can satisfy their "file was downloaded"
  check. Empty the folder by hand before running them.

**Fix sketch:** Narrow the bare excepts in Phase 3; delete the
session-data fixtures at the next deletion ⏸.
