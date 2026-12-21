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
  an element error (`track_manager.py:182-184`), and a `songs.yaml` entry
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
- After Ctrl-C during a browser download, exit can lag until that try's
  deadline (~90 s, up to `BROWSER_TRANSFER_LIMIT`, 300 s, while a partial
  grows): the completion monitor thread is non-daemon.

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
  fails while its render is still in flight, the next track is clicked
  with that render pending. Should the site then shift audio as basket.php
  did on 2026-10-13, the next file has the right name and the wrong audio,
  and is saved. Not observed on the browser path. Since Phase 4 step 2 the
  late-file wait narrows this: a try with no file waits 30 s more before
  the next click. Still open: a render later than ~90 s, a try ended by an
  unidentified file, or one ended by "Monitoring error".
- **Strays.** A file naming another track, or a second copy, stays in the
  song folder under its raw name until the user deletes it. Since Phase 4
  step 2 it no longer trips start detection (F33): only files new since
  the click count.
- **A `-N` that isn't a key.** The site writes key −1 as `-1` (seen live,
  2026-12-20), so `-N` is read as a key. Should anything ever append a
  `-N` counter instead (old fixtures show `(Custom_Backing_Track-1)`,
  origin unknown), a correct key-0 file would fail with
  `key suffix -1, expected +0`. Not seen.
- **Ambiguous track names** (two tracks whose names fold to the same text,
  or a label contained in two names): the file can't be identified and the
  track fails. Not seen on any song.

## First browser download click can get no dialog

**Severity:** Low (costs ~90 s and one retry per miss). Seen in 5 of 8
browser smoke runs on 2026-12-20: twice on a song's first track (step 1
runs, `docs/validation/2026-12-20-phase4-step1-smoke.md`), twice
mid-song in one run (`docs/validation/2026-12-20-phase4-step3-smoke.md`),
and once mid-song in each of `docs/validation/2026-12-20-remove-di-smoke.md`
and `docs/validation/2026-12-20-faster-folder-poll-smoke.md`; then 1 in 31
clicks over 3 songs (`docs/validation/2026-12-20-click-probe-smoke.md`).
The rate varies (about 1 in 10 tries, then 1 in 32); at ~90 s each it is
the browser path's largest avoidable cost (`docs/baselines/2026-12-20-browser-path-phase5.md`).

The click produces no download dialog within 30 s and no file in the 60 s
after; the try fails and the Tier 1 retry downloads the track correctly.

**Cause seen so far: basket.php 503, not a lost click.** Since 2026-12-20
a recorder logs what each click sends (`🔎 Click record` lines,
`CLICK_RECORDER_JS` in `download_manager.py`). On a good click, within
3 ms: the click, `getMix`, `editMix`, `XHR GET /basket.php`. basket.php
replies only when the server has built the mix (0.5–13.3 s, median
5.8 s, 7 of 31 good clicks over 10 s), then the page fetches `begin_download.html` and opens the dialog.
The one miss recorded (*Plush*, `docs/validation/2026-12-20-click-probe-smoke.md`)
sent basket.php like a good click, and it returned **503 after 15.5 s**:
Fastly's first-byte timeout, the same 503 the direct path hits
(`docs/investigations/2026-12-19-basket-503-hypotheses.md`). The page then
never opens the dialog. Earlier misses had no recorder; their page state
(loaded, mixer ready, no overlay) fits the same cause.

Consequences:
- "No late file ever arrived" is no evidence that no render was in flight:
  after a 503 the page never fetches the download link, so a late render
  can't reach the folder.
- The origin may still finish that render late. The 90 s wait before the
  next click is therefore protective, and decision item 4 of "browser path
  time limits" (no immediate re-click) stands on this mechanism. In the one
  case, the next tracks' audio was correct (audio check PASS).
- Shortening the wait needs to know when a 503'd render completes, the
  same question as fix 5's experiment. First data point (hypotheses doc,
  "Experiment 1"): one 503'd render finished within 30 s of the click with
  the right audio.

How to read a record: `#n` numbers a request; `#n → 503 +15483 ms` is its
reply; `pending` means no reply yet; `stale reply` is an earlier click's
request answering; a failed try logs the record again at its end.
Accepted risk: the recorder patches the page's `XMLHttpRequest` and `fetch`,
which a bot check could notice; no CAPTCHA appeared in the first 3 runs.

## Phase 3 minor findings left open

**Severity:** Low. Neither seen live.

**Source:** `docs/investigations/2026-12-19-codebase-review-findings.md`
(F31, F32), carried here at the end of the review (Phase 6, 2026-12-20).

- **F31:** `parse_mixer_script` requires `mixer.setPannings(...)`
  (`session_capture.py`, `_RE_SETPANNINGS`), whose value is never sent, so
  a page that drops it sends the song to the browser. Duplicate track names
  are not checked. Fix sketch: make `pannings` optional.
- **F32:** `ChromeManager` creates `DOWNLOAD_FOLDER` with
  `mkdir(exist_ok=True)` after Chrome has started; a missing parent (the
  external SSD unmounted) raises there and leaves that Chrome process
  running. Fix sketch: check the folder before starting Chrome.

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

The heading is kept for the links that cite it; since Phase 4 step 2 the
browser path's waits **are** bounded. The limits and why: `docs/decisions.md`,
"2026-12-20: browser path time limits (Phase 4 step 2)"; values: the
`BROWSER_*` constants in `packages/configuration/config.py`. Smoke run:
[`docs/validation/2026-12-20-phase4-step2-smoke.md`](validation/2026-12-20-phase4-step2-smoke.md).

**Severity now:** Low. Worst case for an 11-track song whose every
browser try fails with no partial download: 3 tries × ~90 s, then the
song stops and its 8 other tracks are skipped, with no retries ≈ 4.5 min
plus solo and pause time (it was 49.5–99 min).

What remains:

- **Any new partial counts as growth**, including one that isn't this
  click's: a previous try's late partial, a leftover renamed after the
  click, or a finished track that reverts to `.crdownload` ("Finished
  tracks can revert to temp names" above). Each first sighting extends a
  try by at most 30 s and makes its reason "Download incomplete"; only
  continued growth reaches the 5 min cap.
- **"A stopped song retries nothing" has one exception:** a track of it
  that had downloaded but whose `.mp3` vanished afterwards is still queued
  once by `_queue_missing_track_files`.
- **A monitor thread that outlives its join** (unreachable while its own
  deadline holds) is non-daemon: it keeps the driver in use, delays exit,
  and may record a second failure.

**Also legacy-only (fix 6):** if Chrome's download path can't be set
(`set_download_path` fails; the caller logs a warning and goes on), a
download lands in the library root, which `quit()` doesn't watch since
fix 3, so exit can close Chrome on it. Nothing moves it to the song
folder (the log line that claimed so was removed in Phase 4 step 3).

---

## Leftovers from the Phase 2 deletions

**Severity:** Low. Dead or write-only code; no run-time effect.

**Source:** Phase 2 of the 2026-12-19 review plan (deleted; `docs/decisions.md`, "2026-12-20: codebase review complete") (the deletion
PR kept these because the inventory didn't approve them;
`docs/investigations/2026-12-19-dead-code-inventory.md` § 3).

- `_check_and_handle_inline_popups` hides a popup it can't close with
  `style.display = 'none'` (F28). If that ever hits the download dialog's
  element rather than a stray popup, later dialogs could stay hidden. Not
  seen. (Its bare `except:` became `except Exception:` in Phase 6, so
  Ctrl-C now gets through.)
- Live-marked tests (`tests/integration/test_download_fix.py`,
  `tests/integration/test_end_to_end_comprehensive.py`,
  `tests/unit/test_song_folders.py::test_song_folder_creation`) used to
  pass `cleanup_existing=True`, which emptied the song folder first. Now
  a file left from an earlier run can satisfy their "file was downloaded"
  check. Empty the folder by hand before running them.

**Fix sketch:** if a hidden dialog is ever seen, drop the `display:none`
fallback and fail the try instead. (The session-data fixtures were deleted
in Phase 4 step 3.)
