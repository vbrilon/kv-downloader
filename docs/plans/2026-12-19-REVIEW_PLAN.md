# Plan: full codebase review (correctness first, then dead code, then speed)

> **STATUS (2026-12-19): Phases 0–2 done** (PRs #20–#29; #29 removed the
> write-only session file and `--clear-session`). Phase 2 left
> `final_cleanup_pass` to Phase 3 concern 3 (default: delete if that review
> agrees), `packages/di/` to Phase 4, and leftovers in
> `docs/known-issues.md` ("Leftovers from the Phase 2 deletions"). The
> remaining ruff codes are still to be recorded in Phase 6. **Phase 3
> review done** (findings: `docs/investigations/2026-12-19-codebase-review-findings.md`,
> 11 Critical); findings and fix order approved (`docs/decisions.md`,
> "Phase 3 review outcome"). Fix 1 (honest reporting) merged in
> PR #32. Fix 2 (direct-API safety, plus fix 1's deferred minors) merged
> in PR #34 (smoke: *Plush* 10/10 via the browser; direct-API NOT TESTED
> live, Fastly challenged it). Fix 3 (file safety) merged in PR #36 (smoke:
> *Tush* 10/10 via the browser). Fix 4 (mixer state after reload, F9,
> F19, keyed-song folders) merged in PR #37 (smoke: *Fortunate Son* at +2
> and back at 0, 7/7 each, via the browser). **Phase 4 decided**
> (2026-12-20, option 2: keep the browser path, fix it, bound it, delete
> its dead code; `docs/decisions.md`, "the legacy Selenium path's role").
> It runs in three steps; fix 6 is step 1. **Step 1** (browser file
> identity, F8, F14–F16, F20, F26, F29) merged in PR #38 (smoke:
> *Fortunate Son* browser-only at 0 and −1, 7/7 each, audio PASS).
> **Step 2** (browser time limits, F33, late-file wait, stop after 3 failed
> tracks) merged in PR #39 (smoke: *Fortunate Son* browser-only, 7/7, audio
> PASS). **Step 3** (deletions approved at the ⏸: A1–A4, B1–B8, C1 and
> the file-info cache) merged in PR #40 (smoke: *Fortunate Son*
> browser-only, 7/7, audio PASS). `packages/di/` removed in its own PR
> (section D of `docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md`;
> smoke: *Fortunate Son* browser-only, 7/7, audio PASS). **Phase 4 done.**
> **Phase 5 done** (2026-12-20): measured in
> `docs/baselines/2026-12-20-browser-path-phase5.md`; one change approved
> and merged, the browser folder poll at 0.5 s (smoke: *Fortunate Son*
> browser-only, 7/7, audio PASS; `docs/decisions.md`, "Phase 5: browser
> folder poll"). Missed-dialog evidence: a click recorder (PR #45) showed
> the miss is a basket.php 503; experiment 1 (PR #46) and the decision
> "no more 503 experiment rounds for now" leave fix 5 (F7) parked.
> **Next:** Phase 6.
> No open ⏸. This line is the single
> home of progress: update it at the end of every phase (done, next, any
> open ⏸). `HANDOFF.md` only points here.

## Why

The code has grown fix-on-fix as karaoke-version.com changed. 2026-12-19
evidence that it needs a review:

- **Docs had drifted from code.** `docs/architecture.md` claimed direct-API
  failures were retried through the legacy retry tiers (glossary); the code
  never did that (corrected in PR #17).
- **A false success.** A run reported 58/58 tracks complete while 5 had no
  `.mp3` (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`).
  Detection was added in PR #17, but this bug class, "reports success when the
  file is missing or holds the wrong audio", recurs in this repo's history
  (`docs/investigations/2026-07-30-wrong-track-audio.md`,
  `docs/investigations/2026-10-13-basket-503-shifted-audio.md`).
- **Every song hit a basket.php 503 in the last run** and finished in the
  browser: 21 of 46 tracks (46%) went through the legacy path (appendix). The legacy path is a main path, not a
  rare fallback.
- **Lint debt** (appendix). Most bare `except:` are in tests and tools; the
  ones that can swallow a real download failure are in the legacy
  `download_manager.py`.
- **Size:** `karaoke_automator.py` and `download_manager.py` are each over
  1,100 lines. The CLI carries profiling, baseline and A/B modes whose
  current use only the user can confirm (Phase 2 asks).

**Goal:** the code does what it claims, fails loudly instead of reporting false
success, carries no dead weight, and wastes no wait time it can avoid.
**Non-goals:** no new features; no parallel downloads (cancelled as
structurally infeasible, `docs/plans/2026-05-08-tier2-parallel-downloads.md`);
no repo-wide `ruff format` (decision 2026-12-19, `docs/decisions.md`).
Verification tooling the review needs (the audio check, Phase 1) is in scope.

**Scope:** Phase 3's correctness review covers the code that decides whether
a track ends up on disk with the right audio, and whether a good file can be
deleted. Login, config, the progress bar (`progress_tracker`), `packages/di/`
and `tools/` are out of correctness scope on purpose; Phase 2 still
inventories them for dead code.

**Done when:**
- unit tests PASS in a worktree, and in the primary checkout after the last
  merge and `git -C <primary> pull --ff-only`;
- ruff shows no `F401`, `F541`, `I001` and no deprecated-config warning;
  `E722` and `F841` are zero outside `download_manager.py`, and the ones
  there are closed by Phase 3/4;
- the remaining rule codes (`E402` etc.) have one `docs/known-issues.md`
  entry, or a per-file ignore in `pyproject.toml`, with the reason;
- every Phase 2–5 item is decided, implemented or recorded as a known issue;
- docs pass the doc-drift check (Phase 6 checks this list).

## Glossary (where each term lives)

- **Retry tiers:** `karaoke_automator.py` `_retry_song_failures` (Tier 1,
  per song) and `_retry_all_failures` (Tier 2, end of run). They retry with
  the legacy browser flow.
- **Cascade abort:** `CASCADE_ABORT_AFTER_CONSECUTIVE_FAILURES = 2` in
  `_download_all_tracks_direct_api`: after 2 consecutive direct-API failures
  the rest of the song is skipped (`_record_skip_due_to_cascade_abort`).
  Background: `docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`
  (the "precount/mapping cascade").
- **basket.php 503 switch:** the `except BasketTimeoutError` branch in the same
  method, which moves the rest of the song to the browser
  (`docs/investigations/2026-10-13-basket-503-shifted-audio.md`).
- **Fastly challenge handling:** `_download_track_direct_api_clearing_challenge`
  and the CAPTCHA prompt near the top of `karaoke_automator.py`
  (`docs/site-flow/2026-10-13-fastly-bot-challenge.md`).
- **Failure summary vs stats report:** `_display_failure_summary` (built from
  the end-of-run disk check, `_flag_missing_track_files`, since Phase 3
  fix 1) vs `stats.generate_final_report()`
  (`packages/progress/stats_reporter.py`).
- **Reverted renames:** finished `.mp3` files renamed back to `.part`/`.crdownload`
  after the run checked them (2026-12-19 investigation above).
- **Stale files fooling detection:** an older file in the song folder that a
  completion check mistakes for the new download. No investigation doc yet.
- **Legacy naming gap:** `docs/known-issues.md` (the `replace('_', ' ')`
  entry); code in `packages/file_operations/file_manager.py` and
  `download_manager.py`.
- **Audio check:** comparing a new track's loudness envelope with a reference
  file. Method: `docs/investigations/2026-10-13-basket-503-shifted-audio.md`
  § "Diagnostic recipe", which also states its limits. Phase 1 step 4 turns
  it into a tool.
- **Archive (Phase 2):** decision 2026-12-19 #3 in `docs/decisions.md`.
  `tools/archive/` is linked from `tools/README.md`; update docs that cite
  an archived tool.

## Ground rules for the executing session

- Follow the global CLAUDE.md and the project CLAUDE.md, in particular:
  - worktree + `feature/*` branch; one PR per numbered step that changes
    code, plus one docs PR per phase for plan/decision updates;
  - TDD for behaviour changes. Legacy Selenium code that can't be unit-tested
    gets mocked-driver tests where practical and the live smoke run otherwise;
  - the shell/subagent safety rules, which go into every implementer
    dispatch (inline vs subagent implementation is the executor's choice);
  - `PASS`/`FAIL`/`NOT TESTED` reporting;
  - doc-drift check before each code commit.
- **Commands** (run from inside the worktree; worktrees have no venv, and
  `python -m pytest` puts the worktree first on `sys.path`, so the worktree's
  `packages/` is the one tested):
  - tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
    (`pyproject.toml` deselects `live`-marked tests);
  - lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check . --statistics`.
- **Merging:** decision 2026-12-19 #1 in `docs/decisions.md` (self-merge
  after gates; smoke run first for runtime-behaviour changes). Import-only,
  lint-only and test-only changes need no smoke run. While a PR waits for a
  smoke run (declined, or no suitable song), the STATUS line says so and
  later phases continue against `main`, reviewing the open branch where it
  matters.
- **Nothing is deleted without the user's approval at a ⏸** (the Phase 2
  table or the Phase 4 choice), each backed by the same evidence columns.
  "Deleted" means a module, function, CLI flag, tool or feature; ruff's
  removal of unused imports and variables is not covered. A grep that finds
  no importer is not proof: check CLI flags, `tools/`, tests, docs and the
  README too. For each candidate, also list the helpers, attributes and
  config constants only it uses, so the ⏸ covers them: in step 3, deleting
  one method left a whole file cache unused and needed a second ⏸. When a
  deletion rewrites a function that touches user files, have the reviewer
  load the `origin/main` version beside the new one and compare outputs on
  generated inputs (step 3: ~139k filename cases, 0 differences).
- **Live runs:** only via `docs/validation/smoke-test-recipe.md`, one user OK
  per run (one OK may cover a named set of runs), naming the song. Downloads
  hit the user's real account. Which download folder to use: decision
  2026-12-19 #5; how: the recipe. Deleting scratch output needs no OK; it
  never touches the user's folders.
- **Stop points** (⏸) need the user's decision. While waiting at a ⏸, only
  read-only preparation of the next phase is allowed.
- **Decisions** (each ⏸ outcome, each accepted trade-off) go in
  `docs/decisions.md` (what, why, date).
- **Plans for major changes** are written to `docs/plans/YYYY-MM-DD-<topic>.md`
  by the executor, reviewed (gate 1), then deleted when the change lands
  (project convention: landed plans are pruned).
- **New docs** get their index line (CLAUDE.md doc index; `docs/` has no
  index of its own) in the same commit.

## Review gates

**A major change** is any of:
- changes download, fallback, retry or file-finalisation behaviour;
- deletes a module, function, CLI flag or tool;
- changes the legacy Selenium path's structure or timeouts;
- changes logic (not formatting, imports or renames) in more than ~3 files.

Ruff safe auto-fixes, docs, verification tools and test-only changes are not
major. Phases 3 and 4 are review and decision activities; the gates apply to
the changes they produce.

Every **major** change passes two gates, with no exceptions:

1. **Adversarial plan review before implementing**, following
   `~/.claude/docs/adversarial-plan-review.md` (it defines the brief,
   authoritative sources, auto-reject rule, comprehension check and split by
   concern):
   - Reviewer: `Agent(model: "fable", subagent_type: "general-purpose")`;
     Opus only if Fable is unavailable. Never a cheaper tier.
   - Comprehension check once per plan; re-verify every finding yourself and
     reject any you can disprove, with evidence; one re-review via
     `SendMessage`.
   - If the re-review still has blocking findings: ⏸ show the user and
     let them decide. Otherwise report accepted and rejected findings to the
     user (informational) and proceed.
2. **Code review after implementing:** `superpowers:requesting-code-review`
   with the reviewer on `model: "fable"` (else Opus). Fix Critical and
   Important findings, or reject one with evidence (per
   `superpowers:receiving-code-review`); re-review once via `SendMessage`.
   Remaining trade-offs go in `docs/known-issues.md`. The gate must pass
   before merge.

Non-major changes get the global CLAUDE.md § Code Review call (review or
skip), stated in one line in the PR body.

## Phase 0: baseline, and review this plan

1. Review this plan with gate 1 (split into design / structure /
   implementation readiness), including its re-review and ⏸ rule.
2. Re-measure the baseline into the appendix. No live baseline run (see
   Phase 5 step 1).

## Phase 1: cleanup and verification tooling (not major)

1. One PR, test isolation: make
   `tests/unit/test_session_persistence.py::test_session_workflow` independent
   of `.env`. `login_manager.py` imports `USERNAME`/`PASSWORD` into its own
   namespace, so pass `username=`/`password=` to its
   `login_with_session_persistence(...)` calls, or patch
   `packages.authentication.login_manager.USERNAME`/`PASSWORD`.
   PASS: the suite has zero failures in the worktree.
2. One PR, ruff config and safe auto-fix:
   1. move the settings to `[tool.ruff.lint]` in `pyproject.toml`;
   2. break the import cycle the sort would expose: change
      `packages/utils/baseline_tester.py`'s `from ..utils import get_profiler`
      to `from .performance_profiler import get_profiler` (I001 would
      otherwise move `baseline_tester` first in `packages/utils/__init__.py`
      and every test module fails to import);
   3. remove the `patch('karaoke_automator.DownloadManager')` item from each
      of the four `with` statements in `tests/unit/` (3 files; each is the
      last item, so move the `:` to the item before it). The name is an
      unused import F401 removes;
   4. `ruff check . --fix`, **safe fixes only** (no `--unsafe-fixes`).
   PASS: zero test failures; `bin/python -c "import karaoke_automator"`
   succeeds; grep `tests/` for `patch('<module>.<name>')` targets among the
   removed imports finds none. No smoke run (import-only).
3. One PR, `E722`/`F841` in tests, one commit per file. For a
   bare except, narrow it to what its `try` body can raise, or log and
   re-raise; `except Exception` with a log line only in best-effort cleanup.
   For an unused variable, keep the right-hand side if it has side effects.
   Files not run by the unit suite (`tests/integration/`) must pass `ruff`
   and `bin/python -m py_compile <file>`. Phase 2 candidates
   (`packages/utils/performance_profiler.py`, every `tools/` file) wait for
   Phase 2. The `download_manager.py` items go to the Phase 3
   concern-4 brief.
4. One PR, audio check tool (TDD): `tools/audio_check.py`, pure Python
   (ffmpeg via `subprocess` to decode, stdlib maths; the venv has no numpy)
   implementing the audio-check method. Mode 1: compare each track in a
   folder with every track in a reference folder and report each one's best
   match; PASS when the mapping is one-to-one and pairs tracks of the same
   name after normalising `_`/`-`/spaces (legacy naming gap). Mode 2: duplicate scan within one
   folder. Document usage and limits in the smoke recipe, and add its line to
   `tools/README.md`.
5. Leave the remaining codes (`E402`, `F402`, `E741`, `F811`, `F403`) unless
   a file is touched anyway; Phase 6 records them.

## Phase 2: dead-code and feature inventory (deletions are major)

First ask the user which of the CLI modes `--profile`, `--baseline-test`,
`--ab-test`, `--list-baselines` they still use. Then build the evidence table
in `docs/investigations/YYYY-MM-DD-dead-code-inventory.md` (CLAUDE.md index
line in the same commit). Columns: what it is, who references it (the grep
command and its output), whether docs or the README mention it, and a
recommendation (keep / archive / delete). Rows:

- The four CLI modes above, with `packages/utils/baseline_tester.py` and
  `packages/utils/performance_profiler.py`. `@profile_timing` (per-method
  timing for `--profile`) is applied in 8 files and re-exported by
  `packages/utils/__init__.py`, so removal has wide reach. Phase 5 does not
  need it: it measures from log lines. Check whether `docs/baselines/` was
  produced by `--baseline-test`.
- Each file in `tools/`. `probe_*` scripts cited by the cancelled
  parallel-downloads plan's postmortem are archived rather than deleted.
  `tools/probe_script_source.py`'s login is broken (`tools/README.md`):
  recommend fix, archive or delete.
- **Unreferenced functions and constants in kept modules:** for each `def`
  and each constant in `packages/` and `karaoke_automator.py`, grep for
  callers outside its definition and tests. Known leads:
  `final_cleanup_pass()` called with the default `downloads_dir="downloads"`
  (no such folder; real downloads go to `DOWNLOAD_FOLDER`),
  `clear_song_folder`, `validate_audio_content`, and config constants
  `DELAY_BETWEEN_DOWNLOADS`, `DOWNLOAD_TIMEOUT`, `SOLO_ACTIVATION_DELAY*`.
- `packages/di/`: it **is** used (`karaoke_automator.py:34,90-99`). The row
  answers whether the indirection still pays for itself: how many
  implementations each interface has, and whether tests rely on swapping
  them. A recommendation to remove it is a refactor plan, not a deletion.
- `packages/csv_converter/`: used by `tools/csv_to_songs.py`, which the
  README documents, so the default is keep.
- Other CLI flags (`--debug`, `--force-login`, `--max-tracks`,
  `--legacy-selenium-download`) are kept and not listed.

⏸ Present the table. The user decides. Approved deletions and archives then
go through both gates as one plan and one PR; tests of deleted modules go
with them. Removing `@profile_timing` is not a behaviour change (the decorator calls
through when the profiler is off, `performance_profiler.py:98-100`), but
removing the CLI modes edits the `__main__` entry path, which unit tests
don't run: PASS adds `karaoke_automator.py --help` exiting 0 and a live
smoke run. Then Phase 1 step 3's skipped files are finished or deleted.

## Phase 3: adversarial correctness review of the critical paths

**Central question for every reviewer:** *can this code report success when
the track is missing, truncated (file smaller than the size the server
reported, or than the sibling tracks), or holds the wrong audio; fail
silently; or delete or overwrite a good file the user already has?*

Review `main` after Phases 1 and 2 have merged (or per the Merging rule, if
a PR is waiting on a smoke run). Four reviewers, one per
concern, using gate 1's reviewer, brief and auto-reject rule, adapted to code:
every finding cites `file:line` and a concrete failure scenario. Reviewers are
read-only, may run the unit tests, and never run anything live.

1. **Direct-API:** `packages/download_management/direct_api/`, and in
   `karaoke_automator.py` `_download_all_tracks_direct_api`,
   `_download_track_direct_api_clearing_challenge`,
   `_download_single_track_direct_api`, the cascade abort, the 503 switch and
   Fastly handling. Also: hypotheses for why every song 503'd in the last run
   (each with the live observation that would confirm it), and whether the
   song must be abandoned to the browser after one.
2. **Orchestration:** the rest of `karaoke_automator.py`: run/song/track
   flow, retry tiers, missing-file detection (`_missing_track_files`,
   `_flag_missing_track_files`), failure summary vs stats report; plus
   `packages/progress/stats_reporter.py`. Leads: cascade-abort skips and
   direct-API failures don't enter `failed_downloads`, so the summary can
   print "All tracks downloaded successfully!"; the stats count a 503'd
   track twice (51 attempted for 46 tracks, appendix).
3. **File finalisation:** `packages/file_operations/file_manager.py`
   (rename and cleanup), `.part`/`.crdownload` handling, naming consistency
   between paths (legacy naming gap). Named targets:
   - `cleanup_partial_downloads` deletes `.crdownload` files; after a
     reverted rename, such a file is a finished track.
   - `final_cleanup_pass` (handed on by Phase 2) scans a cwd-relative
     `downloads/`, never `DOWNLOAD_FOLDER`. Default: delete it if this
     review agrees.
   - The `__main__` `finally` block of `karaoke_automator.py` deletes
     `*.crdownload` in `DOWNLOAD_FOLDER` at exit.
   - `packages/browser/chrome_manager.py` download-directory handling
     (`Page.setDownloadBehavior`, `wait_for_downloads_to_complete`).

   PR #27 deleted `clear_song_folder`, `cleanup_existing_downloads` and the
   `clear_existing` flag. The
   rename-revert prevention fix (`HANDOFF.md`, `docs/known-issues.md`) goes
   through this concern's fix flow.
4. **Legacy download:** `packages/download_management/download_manager.py`
   (including its 3 remaining bare `except:`) and
   `packages/track_management/track_manager.py` (soloing a track, track
   detection, timeouts).

Brief each reviewer with the past failure classes so they hunt known shapes:
precount/mapping cascade, wrong-track audio, 503-shifted audio, reverted
renames, Fastly challenge pages, stale files fooling detection (glossary and
the docs it cites). Also ask each to list code unreachable from the two
download paths (feeds Phase 4).

Record every finding, with its verdict, in
`docs/investigations/YYYY-MM-DD-codebase-review-findings.md`. Rejected
findings carry the evidence. Each accepted finding gets a severity
(Critical: can report false success, lose or delete a track; Important:
fails loudly but wrongly; Minor) and a proposal: fix, or
`docs/known-issues.md` entry. Fix order: Critical first, then by how often
the path runs. Legacy-path (concern 4) fixes wait for the Phase 4 decision.

⏸ Show the user the accepted findings and proposed fix order. Each approved
fix (or batch of fixes in one file) is one plan, both gates, TDD, one PR, and
a live smoke run before merge.

## Phase 4: decide the legacy Selenium path's role (user decides)

It runs on capture failure, for the rest of a song after a 503, for the rest
of the run after a Fastly block, in the retry tiers, and under
`--legacy-selenium-download`. It carried 21 of 46 tracks in the last run
(appendix), and it is the slowest and most fragile path
(`docs/known-issues.md`, "Legacy Selenium fallback timeouts unbounded").
Lay out options with trade-offs, informed by Phase 3:

1. keep it as is (the deferred concern-4 fixes then proceed);
2. bound its timeouts and remove code none of those cases reach (list it,
   with how you know it's unreachable);
3. something simpler, e.g. retry direct-API after a 503 instead of
   abandoning the song. Only viable if Phase 3 shows the 503 rate or the
   late-render shift can be handled on the direct path; spell out what each
   case would then do.

⏸ The user picks. Options 2 and 3 then go through both gates, the concern-4
fixes that still apply, and a smoke run in the recipe's browser-only mode.

## Phase 5: efficiency, measured waste only

1. Measure a wall-clock budget per run, per song and per path from log
   timestamps (appendix method). "Before" is the appendix plus the log of
   the user's next real batch (a one-song smoke run adds less than either): direct-API basket/render/transfer, time
   lost to each 503, browser-path tracks, the end-of-run download wait, and
   per-song overhead. Then the fixed waits: the `time.sleep(` calls in
   `karaoke_automator.py` and `packages/`, `BETWEEN_TRACKS_PAUSE` and the
   other wait and timeout constants in `packages/configuration/config.py`,
   with how often each runs.
2. For each cost, find out why it exists (`git log -S`, docs) before
   proposing a change. Some waits pace the server and prevent 503s
   (`docs/investigations/2026-10-13-basket-503-shifted-audio.md`).
3. ⏸ Propose to the user only changes with an estimated saving and a
   rollback (revert the PR, or a config constant). Approved changes go
   through both gates, then a smoke run. A single run cannot show a change
   in the 503 rate: report its 503 count against the baseline rate, and rely
   on the rollback. Record before and after in a new `docs/baselines/` file
   (the appendix is deleted with this plan).

## Phase 6: docs and wrap-up

- Run the `doc-drift` skill over everything the review changed: README (CLI
  flags; also `python csv_to_songs.py` should be `tools/csv_to_songs.py`),
  `docs/architecture.md`, `tools/README.md` (it lists 9 inspection scripts
  and only 2 exist; match the Phase 2 outcome), the CLAUDE.md test count and
  doc index, and `docs/known-issues.md` (delete resolved entries; record the
  remaining ruff codes).
- Check the "Done when" list.
- Write the outcome to `docs/decisions.md`. Before deleting this plan, run
  `grep -rn REVIEW_PLAN docs/ *.md` and fix every live link: leave dated
  `docs/handoff-*` archives alone, and in `docs/decisions.md` append a
  note rather than rewrite an entry; then delete the plan and
  run `/handoff`. If work remains, keep the plan with an updated STATUS.

## Appendix: baseline measured 2026-12-19 (Phase 0)

Run in the worktree at `f7864f1` with the primary's `bin/` (written
`$P/python`, `$P/ruff`, `P=/Users/victorbrilon/Code/kv-downloader/bin`),
except the log, which lives only in the primary checkout (copy:
scratchpad `automation-2026-12-19.log`, not durable).

```
$ $P/python -m pytest tests/unit/ -q
1 failed, 486 passed, 12 deselected, 61 subtests passed in 26.74s
FAILED tests/unit/test_session_persistence.py::test_session_workflow
  (login_with_session_persistence returns False before reaching the mocked
   login(): no USERNAME/PASSWORD without .env.)

$ $P/ruff check . --statistics
warning: The top-level linter settings are deprecated ... 'ignore' -> 'lint.ignore', 'select' -> 'lint.select'
118 I001 [*] unsorted-imports
 87 F401 [*] unused-import
 80 E402 [ ] module-import-not-at-top-of-file
 48 F541 [*] f-string-missing-placeholders
 18 F841 [ ] unused-variable
 17 E722 [ ] bare-except
  2 F402 [ ] import-shadowed-by-loop-var
  1 E741 [ ] ambiguous-variable-name
  1 F811 [ ] redefined-while-unused
  1 F403 [ ] star-import
Found 373 errors.
[*] 253 fixable with `--fix` (18 unsafe fixes available with `--fix --unsafe-fixes`).

$ $P/ruff check . --select E722,F841 --output-format concise   (per file, summarised)
E722: download_manager.py 5, performance_profiler.py 1, tests/integration 8,
      tests/unit/test_attribute_structure.py 1, tools/inspection 2
F841: download_manager.py 1, tests 14, tools 3

$ $P/ruff format --check .
112 files would be reformatted, 28 files already formatted

$ find . -name "*.py" | xargs wc -l | sort -n | tail -5
  809 ./packages/track_management/track_manager.py
  838 ./packages/file_operations/file_manager.py
 1144 ./karaoke_automator.py
 1177 ./packages/download_management/download_manager.py
27752 total

$ grep -rn "time\.sleep(" --include=*.py karaoke_automator.py packages | wc -l
24   (track_manager.py 9, karaoke_automator.py 6)
```

Last live run, `logs/automation.log` 2026-12-19 20:10–20:24, 5 songs:

```
$ grep "Stats: Finished song" logs/automation.log
One Way Or Another 11/11 in 197.0s | Fortunate Son 7/7 in 117.3s |
Rockin In The Free World 8/8 in 136.4s | Plush 10/10 in 192.3s | Tush 10/10 in 120.2s
  → 46 tracks in 763.2 s of song time = 16.6 s/track overall

$ grep -c "switching the rest" logs/automation.log      → 5 (one basket.php 503 per song)
$ grep -c "Clicking download button" logs/automation.log → 21 (browser-path tracks)
$ grep "Timeout waiting for downloads" logs/automation.log → 1 (60 s wait at exit)
logs/automation_stats.json: total_tracks_attempted 51, completed 46

$ grep "✅ direct-API:" logs/automation.log \
  | sed -E 's/.* in ([0-9.]+)s \(basket ([0-9.]+)s, render ([0-9.]+)s, transfer ([0-9.]+)s\).*/\1 \2 \3 \4/' \
  | sort -n | awk '{n++; t+=$1; b+=$2; r+=$3; x+=$4; a[n]=$1} END {printf "n=%d mean %.1f (basket %.1f, render %.1f, transfer %.1f) median %.1f min %.1f max %.1f\n", n, t/n, b/n, r/n, x/n, a[int((n+1)/2)], a[1], a[n]}'
n=25 mean 14.6 (basket 4.8, render 4.7, transfer 5.1) median 11.8 min 5.9 max 53.0
```

Carried over from the 2026-12-19 measurement and re-checked by the Phase 0
reviewers: the 9 CLI flags (`grep -n "add_argument('--" karaoke_automator.py`);
9 files import the profiler outside its own modules, 8 of them apply
`@profile_timing`; `tools/` has 18 `.py` files (13 top level, 5 in
`tools/inspection/`).
