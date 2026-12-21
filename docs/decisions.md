# Decision log

Material decisions: what, why, date. Never rewrite an entry; supersede it
with a new one that names the old. Routed from the CLAUDE.md doc index.

## 2026-12-19: codebase review ground rules

Context: `docs/plans/2026-12-19-REVIEW_PLAN.md`. Approved by the user.

1. **Self-merge after gates; smoke before merge for behaviour changes.** A
   review PR merges once its gates pass. One that changes runtime behaviour
   of the direct-API, Selenium, download, retry or finalisation code merges
   only after a live smoke run passes; if the user declines the run, the PR
   stays open. Why: unit tests mock the site, and the false-success bugs in
   this repo only showed live.
2. **No repo-wide `ruff format`.** 112 files would change, burying every later
   review diff. Format only what a change touches anyway, if at all.
3. **"Archive" means `tools/archive/`** with a README line per file saying why
   it was kept, so docs that cite an archived tool still resolve.
4. **Ask before inventorying the CLI modes.** The profile, baseline and A/B
   modes' current use is only known to the user, so the dead-code inventory
   starts by asking.
5. **Smoke runs default to a scratch download folder.** Re-downloading a
   finished song into a scratch folder avoids moving the user's Dropbox
   folders and gives a reference for an audio check. Finalisation changes, where Dropbox sync matters, use a new song in the
   real folder or, with the user's OK, a throwaway folder inside `~/Dropbox`. Why: moving a folder out
   of a synced Dropbox folder deletes it in the cloud, and the recipe's
   file-count check can't tell wrong audio from right.

## 2026-12-19: Phase 2 dead-code inventory outcome

Context: [`docs/investigations/2026-12-19-dead-code-inventory.md`](investigations/2026-12-19-dead-code-inventory.md)
(review plan Phase 2). The user approved every recommendation as written.

1. **Delete the baseline/A-B modes** (`--baseline-test`, `--ab-test`,
   `--list-baselines`, `baseline_tester.py`). Why: unused, and they cannot
   vary config (inventory § 1).
2. **Delete `--profile`, `performance_profiler.py` and `@profile_timing`.**
   Why: unused since 2026-05-08; Phase 5 measures from log lines.
3. **`tools/`: keep 3, archive 11, delete 3** as listed in inventory § 2.
   `probe_script_source.py` is archived, not fixed.
4. **Delete the unreferenced functions and constants** in inventory § 3,
   with their tests, including `clear_song_folder` and the
   `clear_existing`/`cleanup_existing` parameters.
5. **Hand on:** `final_cleanup_pass` to Phase 3 concern 3 (default delete
   if that review agrees); `packages/di/` removal to Phase 4.
6. All approved deletions and archives ship as one plan and one PR through
   both review gates, with `--help` exiting 0 and a live smoke run.

## 2026-12-19: Phase 2 archive count is 13, not 11

Supersedes item 3 of "Phase 2 dead-code inventory outcome" above, which said
"archive 11". The inventory § 2 table that item approves lists 13 files to
archive (7 tier-2 probes, 3 mixer-state probes, `probe_script_source.py`,
`inspect_selectors.py` and `verify_solo_button_detection.py`), and all 13
went to `tools/archive/` (index: `tools/archive/README.md`). Why: the table
is what the user approved; "11" was a miscount. Keep 3 and delete 3 stand.

## 2026-12-19: remove the write-only session file and `--clear-session`

PR #29. A follow-up to Phase 2, approved by the user.

1. **What:** delete `LoginManager.save_session` and its two calls,
   `LoginManager.clear_session`, the `session_file` parameter (and the
   `.cache/` it created), `SESSION_MAX_AGE_SECONDS`, and the
   `--clear-session` CLI flag, with their tests and docs.
2. **Why:** no reader. At `cba4726`, `grep -rn -e 'pickle.load' -e
   'session_file' --include=*.py packages` found no `pickle.load`. The only
   uses of `session_file` were `__init__` (`login_manager.py:30-44`), the
   writer (`:409`) and the unlink (`:422-423`). Login persists via
   `chrome_profile/`.
   `--clear-session` only deleted that file, so it never logged anyone out.
   `SESSION_MAX_AGE_SECONDS` had no reader since PR #27.
3. **The flag:** the user chose to drop `--clear-session` rather than keep
   it pointing at nothing. `--force-login` stays.
4. **The file already on disk:** the primary checkout's
   `.cache/session_data.pkl` (session cookies, mode 644) is no longer
   written. The user approved deleting it and the then-empty `.cache/` by
   hand after the merge. `.gitignore` keeps its `.cache` and
   `session_data.pkl` lines.

## 2026-12-19: Phase 3 review outcome

Context: [`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md)
(review plan Phase 3). Approved by the user.

1. **Findings and fix order approved as written** in that doc (§ Proposed
   fix order). Each fix: one plan, both gates, TDD, one PR, smoke run.
2. **A changed `key` is a separate download.** A song already downloaded at
   one key and requested at another must be downloaded again, not skipped
   as "already downloaded", and must not overwrite the other key's files.
   Why: the re-run skip checks only that `<track>.mp3` exists (finding
   F12), so today a key change silently yields old-key audio. Naming
   (folder or filename) is decided in that fix's plan.

## 2026-12-20: honest end-of-run reporting (Phase 3 fix 1)

Context: findings F1–F4, F13, F24, F25 in
[`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md).
Approved by the user; how it works: `docs/architecture.md` § "End of run".

1. **The song folder is the summary's truth.** Every expected track is
   checked for its `.mp3` at the end of the run; failure paths only add a
   reason. Why: every false "All tracks downloaded successfully!" came from
   a failure path that forgot to report itself.
2. **One song's unexpected error is recorded and the run continues.** Why:
   one bad song shouldn't cost the rest of the batch.
3. **Chrome gone and an unsolved Fastly CAPTCHA stop the run.** Why:
   nothing else can work without Chrome; continuing past an unsolved
   CAPTCHA would pop it again for every song (180 s each) against a site
   that is bot-checking the account.
4. **Exit codes 0/1/130** (clean / anything missing or failed / interrupted).
   Accepted limits: `docs/known-issues.md`, "Honest-reporting limits".

## 2026-12-20: direct-API safety (Phase 3 fix 2)

Context: findings F2, F5, F6, F11, F12, F18, F30 in
[`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md),
plus fix 1's deferred minors. The user approved the design; how it works:
`docs/architecture.md` § "Reliability: the fallback chain" and § "End of run".

1. **A basket.php request that may have reached the server sends the rest
   of the song to the browser, like a 503.** Only a request that provably
   never left (connect timeout, refused, DNS: urllib3's
   `MaxRetryError(NewConnectionError)`) fails just the track. Why: a request
   the server got can render late and shift later tracks by one
   (2026-10-13), and `requests` can't tell a read timeout from a slow render.
2. **begin_download.html: a failed poll doesn't stop polling; if any poll
   failed and no render was accepted by the deadline, the rest of the song
   goes to the browser.** Why: a render is in flight once basket.php was
   sent, and a failed poll may have hidden it; failing only the track would
   leave it to land on the next track. So one blip plus an ordinary stall
   costs the browser for the rest of the song: slower, accepted as safe. A failed baseline snapshot (nothing in flight
   yet) goes to the browser too, which is safe but needless: accepted to
   keep one rule.
3. **Files are set aside as `.leftover`, never deleted or overwritten, and a
   file that can't be read is never moved** (the song fails instead). Why: a
   reverted `.part` can be the only copy of a finished track (2026-12-19).
4. **A track file counts only at 256 KiB or more with an MP3 header**, for
   the re-run skip, the end-of-run check and a fresh fetch. Measured
   2026-12-20 over the whole library:
   `find -L ~/Dropbox/New_Song_Tracks -name '*.mp3' -type f | wc -l` → 633;
   `… -exec stat -f '%z' {} + | sort -n | sed -n 1p` → 5659670;
   `… -print0 | xargs -0 -n1 sh -c 'head -c 3 "$0" | xxd -p' | sort | uniq -c`
   → `633 494433` (all `ID3`).
5. **The accepted render's hash is recorded before the fetch, with no
   exception.** Why: restoring it after a fetch-stage bot check would let
   the retry accept the old render while the retry's own basket render
   stays in flight (F7).
6. **Made by the executor after the user approved the design; the user
   accepted all five on 2026-12-20:** item 1's never-sent split (the design
   said "read timeout → 503, anything else fails the track"), item 2, item
   3's unreadable-file rule, the floor on a fresh fetch (item 4), and item 5.
   All were raised by the gate 1 review and lean to the safe side.

## 2026-12-20: file safety (Phase 3 fix 3)

Context: findings F10, F17, F21, F22, F23 in
[`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md).
The user delegated the design calls for this fix (2026-12-20); each one
follows the findings' own proposal or a gate 1 review finding.

1. **`.crdownload` at song start is set aside as `.leftover`, never
   deleted** (F10). A finished track can revert to that name, and a
   deletion syncs to Dropbox; left in place it would fool the browser
   path's download detection.
2. **`quit()` waits only on a `.crdownload` written in the last 30 s, directly
   in the last browser download's folder** (F17). A reverted track anywhere
   in the library used to hold every exit (and each headless CAPTCHA swap)
   for 60 s; a rename keeps the old mtime, so a revert no longer looks
   live. A download that stalls 30 s at exit is abandoned: by then its
   track is already reported failed or missing, and the partial becomes a
   `.leftover` at the next song start.
3. **A song folder that can't be created raises** (F21) instead of using
   the library root, where tracks would overwrite other songs' tracks.
4. **`final_cleanup_pass`, its helpers and the `__main__` `*.crdownload`
   glob are deleted** (F22, F23). This settles hand-on #5 of "2026-12-19: Phase 2
   dead-code inventory outcome": the reviewers agreed it was dead and could only
   rename finished files.
5. **Accepted:** `.crdownload.leftover` files from interrupted browser
   downloads now pile up like fix 2's `.leftover` files
   (`docs/known-issues.md`, "Direct-API safety limits (fix 2)"); a
   download that lands in the library root when Chrome's download path
   can't be set is not watched at exit (legacy path, fix 6).

## 2026-12-20: mixer state after reload (Phase 3 fix 4)

Context: findings F9, F19 and F12's key part in
[`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md).
Accepted limits: `docs/known-issues.md`, "Mixer state limits (fix 4)".

1. **Before every browser download the page's key and intro count are read
   live; on a mismatch the page is reloaded and both set again; if they
   are still wrong the track fails** (user's choice, 2026-12-20). Why: the
   page's state can differ from the song's (a reload, or the site
   remembering an earlier key: `docs/site-flow/2026-05-09-mixer-state-capture.md`
   § "Live check, fix 4"), and before this the browser path saved such
   tracks at the wrong key or without the count-in as success (F9). Key 0
   is set like any other key, not assumed. A page without the
   intro-count checkbox skips the intro-count part.
2. **The direct path sends `precount=1` itself, and songs with a key ≠ 0
   download only through the browser** until a direct-API render at a
   changed key is verified live. Why: the render follows basket.php's
   params, and a reload can leave the page's intro count off (F19); no
   live evidence shows that basket.php renders `pitch` ≠ 0, and the
   server's name for a keyed render (`…Custom_Backing_Track+2).mp3`, seen on
   the browser path) defeats the direct path's track-label check
   (`docs/site-flow/2026-05-09-mixer-state-capture.md` § "Live check,
   fix 4"), while the browser path checks the key on the page. Costs keyed songs the direct path's speed; no song sets a key
   today.
3. **A song at a non-zero key downloads into `<name> (+N)/`** (e.g.
   `Tush (+2)`; user's choice, 2026-12-20); key 0 keeps `<name>/`. Stats and
   the summary keep the song's name. This settles the naming left open by
   "2026-12-19: Phase 3 review outcome" item 2. Why a folder rather than a
   filename suffix: track names stay the same, so the re-run skip and the
   end-of-run check work unchanged.

## 2026-12-20: the legacy Selenium path's role (Phase 4)

User's choice at the Phase 4 ⏸ (`docs/plans/2026-12-19-REVIEW_PLAN.md`
§ Phase 4): **option 2, keep the browser path, fix it, bound its timeouts
and remove code no download reaches.**

Why:
- It can't go: it carried 21 of 46 tracks in the last full run
  (2026-12-19), and every track in the four smoke runs since. Fastly blocks
  the direct path once clearance expires, and keyed songs always use the
  browser (fix 4).
- Keeping it as is leaves Critical F8 (any new file is renamed to the
  current track, so a song can shift by one) and waits with no bound
  (`docs/known-issues.md`, "Legacy Selenium fallback timeouts unbounded").

Not chosen, for now:
- Option 3 (stay on direct-API after a 503) only cuts how often the browser
  runs. It does nothing when Fastly blocks the direct path, and it waits on
  fix 5's experiment (F7). It may come later as an addition.
- Dropping direct-API (browser only): raised because run B of fix 4 took
  14.6 s/track via the browser, against 12.1 s/track direct (2026-05-09
  baseline). Not decided: one song, and the renders may have been cached
  (run A of the same song took 36 s/track including one retry).

How it runs: each step is one plan, both review gates, TDD and a smoke run
in the recipe's browser-only mode. Correctness first (F8, then the other
concern-4 findings that still apply: F14–F16, F20, F26–F29, F33). Then the
timeout bounds. Then the deletions: each item is listed with its evidence
for the user's OK before it goes (plan § Ground rules).

## 2026-12-20: browser path file identity (Phase 4 step 1)

Context: findings F8, F14–F16, F20, F26, F29 in
[`docs/investigations/2026-12-19-codebase-review-findings.md`](investigations/2026-12-19-codebase-review-findings.md);
filename format: [`docs/site-flow/download-filename-format.md`](site-flow/download-filename-format.md).
Accepted limits: `docs/known-issues.md`, "Browser file-identity limits
(Phase 4 step 1)".

1. **A browser download is saved under a track's name only when its site
   filename names that track** (F8). The folder is snapshotted before the
   click and only files new since then count, so a file from before the
   click (an earlier track's late render) is never taken; the old
   "existing unprocessed" clause, which only existed because the snapshot
   came after the click, is gone.
2. **A new file with no site label fails the track; a file naming another
   track is left in place with a warning** (both the user's choices,
   2026-12-20). Why: the first can't be identified, so saving it risks a
   wrong track reported as success; the second is most likely an earlier
   track's late render, so it says nothing about the current track, and
   deleting it isn't this code's call.
3. **Two additions of the executor's, kept through gate 1:** (a) the
   filename's key suffix must equal the song's key; it checks what the
   server rendered, where fix 4 checks the page. (b) A label that names no
   track or several fails the track; the direct path accepts that case with
   a warning, but it has a hash check to fall back on and the browser path
   doesn't.
4. **A renamed file must pass `is_usable_track`, and a failed rename fails
   the track** (F15, F29); `validate_audio_content` only logs.
5. **A download dialog left open by the previous track is closed before the
   click, or the track fails** (F16). The 30 s wait for the dialog after the
   click still carries on: giving up early would leave a render in flight,
   and (1) now stops a wrong file being saved.
6. `adjust_key` reports a key it can't confirm (F14); the solo checks use
   the A/B-bucket selectors (F20) and fail when they can't read the other
   solo buttons (F26).
7. **Where the rest of concern 4 went:** F33 (start detection fires on any
   audio file) and a bounded wait for a late render before the next click
   go to Phase 4 step 2 (timeouts); F28 to step 3 (most of that code is on
   the deletion list); F27 (slow first solo) to Phase 5.

This supersedes the parser half of the reason in "2026-12-20: mixer state
after reload (Phase 3 fix 4)" item 2: the label parser now reads keyed
names. Keyed songs stay browser-only for that entry's other reasons.

## 2026-12-20: browser path time limits (Phase 4 step 2)

Context: `docs/decisions.md`, "the legacy Selenium path's role (Phase 4)"
and item 7 of "browser path file identity (Phase 4 step 1)";
`docs/known-issues.md`, "Legacy Selenium fallback timeouts unbounded".
Data: 23 browser downloads in the 2026-12-20 smoke logs took 7.7–37.6 s
from click to finished file (median 15.3 s, p90 28.1 s).

The user's choices (2026-12-20):

1. **One time limit per try, counted from the download click: 60 s for a
   file to appear.** While a partial download (a `.crdownload` new since
   the click) keeps growing, the try keeps waiting, up to 5 min from the
   click. Replaces the chain of waits (30 s dialog, 30 + 30 s start
   detection, 60 s readiness, 90 s monitor) that let one try run ~4–5 min.
2. **A late file is waited for and kept.** When no file has appeared 60 s
   after the click, the try waits up to 30 s more before the next track's
   click, so two renders are never in flight at once; a file arriving then
   whose name says it is this track is saved as the track, through the
   same name check (step 1).
3. **The browser path stops a song after 3 failed tracks in a row**; the
   rest are reported as failed and not retried this run, as on the
   direct path (which stops after 2). 3, not 2, because a song's first
   click sometimes gets no dialog on its own.
4. **The first-click miss gets evidence, not a fix**: when a click gets no
   dialog, the page's state is logged; a fix waits for the cause. Clicking
   again at once is unsafe: two renders in flight.

5. **A song stopped this way retries nothing** (the user's ruling after
   gate 1, 2026-12-20): the 3 failed tracks leave the retry queue too, as
   on the direct path. Worst case for an all-failing song: ~4.5 min, not
   ~13.5. A re-run picks the song up again.

Executor's additions: a partial that stops growing for 30 s ends the try,
but never before 90 s after the click (the late-file wait still applies);
start detection is the monitor's own (only files new since the click count,
F33), so `FileManager.wait_for_download_to_start` leaves the browser path
(its removal is step 3's, with evidence); both retry tiers stay for
tracks of songs not stopped, each try now bounded.

## 2026-12-20: Phase 4 step 3 deletions

The user approved, at the step 3 ⏸, every row the evidence table
recommended for deletion
(`docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md`):
A1–A4 (functions nothing calls, with the tests that only test them),
B1–B8 (branches and parameters no input reaches), and C1 (the session-data
test fixtures). Section E stays as it is.

`packages/di/` (section D) is removed in a **separate PR** after this one,
with its own browser smoke run, so a wiring change can't hide in a large
deletion diff.

## 2026-12-20: Phase 5: browser folder poll

Context: Phase 5 of `docs/plans/2026-12-19-REVIEW_PLAN.md`; measurement in
`docs/baselines/2026-12-20-browser-path-phase5.md`.

The user approved (2026-12-20) one change: the browser monitor polls the
song folder every 0.5 s (`DOWNLOAD_CHECK_INTERVAL`), dropping the 2 s
interval it used while a partial existed. Why: each poll is one local
folder listing, and the old interval left ~1 s of detection lag per track.
Measured: ready → file found, median 2.1 s → 1.6 s. Rollback: revert, or
raise the constant.

Not changed, with reasons in the baseline file: the 90 s missed-dialog
wait (stays until a missed click is shown to start no render; item 4 of
"browser path time limits" still holds), the direct-API render poll, and
the small fixed sleeps.

## 2026-12-20: no more 503 experiment rounds for now

Context: `docs/investigations/2026-12-19-basket-503-hypotheses.md`,
"Experiment 1" (one 503'd render finished within 30 s with the right
audio; the polling triggered Fastly's challenge).

The user agreed (2026-12-20) to stop there. Why: a few more samples can't
show that a 503'd render *always* finishes in time with the right audio,
which is what shortening the browser miss wait or fix 5 (F7) would need;
the saving is ~1–3 min per batch on infrequent runs; each round costs live
runs and risks a CAPTCHA. The click recorder keeps logging every browser
miss on real runs. If fix 5 is pursued later, fund the content check
against each track's source audio (hypotheses doc, "Stronger alternative")
rather than more timing samples.

## 2026-12-20: codebase review complete (Phase 6)

Context: the 2026-12-19 review plan, deleted at the end of Phase 6 (last
version: `git show f9fb2f3:docs/plans/2026-12-19-REVIEW_PLAN.md`). Entries
above that cite `docs/plans/2026-12-19-REVIEW_PLAN.md` mean that version.

Phase 6 (PRs #48, #49 and this one): doc-drift over README,
`docs/architecture.md`, `tools/README.md`, CLAUDE.md and
`docs/known-issues.md`; where doc and code disagreed and neither was a
regression, the user chose "fix the docs to match the code". The user chose
to fix, not record, the last 3 bare `except:` (the popup closer now also
runs on the main thread, so they swallowed Ctrl-C); smoke:
`docs/validation/2026-12-20-phase6-small-fixes-smoke.md`. The remaining
E402s (tests and tools set `sys.path` before importing, to run as scripts)
are ignored per file in `pyproject.toml`; the one E741 was renamed.

"Done when", checked 2026-12-20:
- Unit tests in a worktree: **PASS** (658 passed, 11 deselected). In the
  primary checkout after `pull --ff-only`: run by the user after this merge
  (the agent may not run git there); result in the handoff.
- Ruff: no `F401`, `F541`, `I001`, no deprecated-config warning; `E722`
  and `F841` zero everywhere: **PASS** (`ruff check .` reports 0).
- Remaining rule codes recorded with a reason: **PASS** (`pyproject.toml`
  per-file ignores).
- Every Phase 2–5 item decided, implemented or recorded: **PASS**. F7
  (fix 5) is parked by "no more 503 experiment rounds for now"; F27 (slow
  first solo) did not show in the Phase 5 measurement (solo, verify, click
  ~0.5 s); F31 and F32 went to `docs/known-issues.md`, "Phase 3 minor
  findings left open".
- Docs pass the doc-drift check: **PASS** for the claims checked. Dated
  records (investigations, baselines, validation notes, handoff archives)
  were left as written.

## 2026-12-20: F31 closed, F32 fixed

- **F31 (`pannings` required by `parse_mixer_script`): keep it required.**
  The finding said the value is never sent; it is. `_call_basket`
  (`direct_downloader.py`) copies every captured template param, `pannings`
  included, into the basket.php request. Dropping it would send a request
  whose render is unknown (the fixture song pans one track to -100), so a
  page without `mixer.setPannings(...)` keeps going to the browser, the safe
  outcome. The duplicate-track-name half was a suspicion and stays unchecked.
- **F32 (Chrome left running when the download root is missing): fixed** by
  calling `setup_folders()` before `setup_driver()` in `karaoke_automator.py`
  and `tools/probe_track_mapping.py`; a missing drive now raises before
  Chrome starts. Test: `test_missing_download_root_fails_before_chrome_starts`.

## 2026-12-20: MP3 transfer deadline

What: `_fetch_mp3` gives each fetch try a total deadline,
`MP3_TRANSFER_DEADLINE_S` = 90 s (`direct_downloader.py`). Past it the try
raises `MP3FetchError`, the `.part` is removed, and `_fetch_mp3_with_retry`
reconnects (3 tries). Test: `TestTransferDeadline`.

Why: the request's `timeout=180` is per read, so a slow trickle never trips
it; three tracks took 5–8 min on 2026-10-13. The user chose to build it
before a slow `transfer` time was logged (the known-issue's precondition),
since the elimination evidence is strong and the downside is bounded.

Trade-offs accepted:
- 90 s, not the sketch's 60 s: about 7× the slowest normal transfer seen
  (12.2 s, 5.7 MB), leaving room for a long song on a slow connection.
- Worst case: a try ends at the first chunk after 90 s, and one read can
  still wait the per-read `timeout=180`, so a try can last ~270 s and 3 tries
  ~13.5 min; a steady trickle ends nearer 3 × 90 s. Then the track fails as
  other fetch errors do. Before, a trickle had no bound. Tightening the
  per-read timeout was left out of scope.
- The live smoke can't make the CDN slow: the new path is covered by unit
  tests only. Open questions stay in `docs/known-issues.md`, "Slow
  direct-API MP3 transfers".

## 2026-12-20: standing OK for live smoke tests

What: the user said "you may always run live smoke tests without asking me".
Live smoke runs following `docs/validation/smoke-test-recipe.md` need no
per-run OK. This supersedes the per-run OK naming the song that the handoffs
asked for until now.

Scope: smoke runs only. A real run that downloads new songs into the real
library folder is not a smoke test and still starts from the user's request.

## 2026-12-20: keyed songs stay on the browser

What: songs with a `key` other than 0 keep downloading through the browser
only; the key gate in `_download_all_tracks` stays. This supersedes the
"until a direct-API render at a changed key is verified live" condition in
"mixer state after reload (Phase 3 fix 4)" item 2.

Why: a live experiment found a structural blocker. At a non-zero key the
page serves pitched tracks as `p<key>.mp3`, so capture can't read their
source ids, which `trackslevels` needs, and no other field holds them
(`docs/site-flow/2026-05-09-mixer-state-capture.md` § "Track URLs at a
non-zero key"). The user chose to record and stop over probing a
capture-at-key-0 workaround: keyed songs are rare (none queued), so the
gain is small. Evidence: `docs/validation/2026-12-20-direct-api-keyed-experiment.md`.

## 2026-12-21: summary lists only this run's set-aside files

What: the end-of-run summary ends with a `📦 SET ASIDE` list of the paths
`set_aside` created during this run (PR #56). It doesn't make a run unclean.
The record clears at the start of `run_automation`.

Why: the user chose this over scanning every song folder of the run for
`*.leftover*`. The scan would also show older runs' leftovers, but it would
repeat the same files every run until they are deleted by hand. Trade-off
accepted: older leftovers stay out of the summary; find them with the `find`
in `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
(`docs/known-issues.md`, "Direct-API safety limits").

## 2026-12-21: delete leftovers once the song is complete

What: at the end of a run, every `.leftover` in a song folder of the run
whose every track (not only the `--max-tracks` ones) has a usable `.mp3` is
deleted, this run's and earlier runs'. Folders with a track missing keep
theirs, listed in the summary with the reason. `--keep-leftovers` keeps
everything. This supersedes "2026-12-20: direct-API safety" item 3 for
`.leftover` files ("never deleted"; setting aside still never overwrites,
and an unreadable file is still never moved) and "2026-12-21: summary lists
only this run's set-aside files" (the summary now lists the run's song
folders, deleted and kept).

Why: the user didn't want to clean up by hand after every download. The
reason for never deleting, that a reverted `.part` can be the only copy of a
finished track, doesn't apply once every track of the song has a usable
`.mp3`. The rule is per song, not per track, because browser leftovers keep
the site's raw name (`…(Organ_1_Custom_Backing_Track).mp3.crdownload`) and
don't name a track directly; the user chose the simpler rule.

Trade-offs accepted:
- A usable `.mp3` (size and header) can still hold the wrong audio, and the
  leftover deleted beside it could have been the right one. The user hears
  a wrong track while setting up and re-downloads it.
- The rename-revert investigation needs its leftovers as evidence: its run
  uses `--keep-leftovers`
  (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
  § "How to confirm the cause").
