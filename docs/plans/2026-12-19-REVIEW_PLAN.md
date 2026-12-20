# Plan: full codebase review (correctness first, then dead code, then speed)

> **STATUS (2026-12-19): NOT STARTED.** Written at the end of the 2026-12-19
> session for a new session to execute. Routed from `HANDOFF.md` and the
> CLAUDE.md row for `docs/plans/`.

## Why

The code has grown fix-on-fix as karaoke-version.com changed. 2026-12-19
evidence that it needs a review (facts and their commands are in the
appendix):

- **Docs had drifted from code.** `docs/architecture.md` claimed direct-API
  failures were retried through the legacy retry tiers; the code never did
  that (corrected in PR #17).
- **A false success.** A run reported 58/58 tracks complete while 5 had no
  `.mp3` (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`).
  Detection was added in PR #17, but this bug class, "reports success when the
  file is missing or holds the wrong audio", recurs in this repo's history
  (`docs/investigations/2026-07-30-wrong-track-audio.md`,
  `docs/investigations/2026-10-13-basket-503-shifted-audio.md`).
- **Lint debt:** 373 ruff errors, including 17 bare `except:` that can swallow
  real failures and 87 unused imports.
- **Size:** `karaoke_automator.py` is 1,144 lines and `download_manager.py`
  (legacy path) is 1,177. The CLI carries profiling, baseline and A/B modes
  of unknown current use.

**Goal:** the code does what it claims, fails loudly instead of reporting false
success, carries no dead weight, and wastes no wait time it can avoid.
**Non-goals:** no new features, and no parallel downloads (cancelled as
structurally infeasible, `docs/plans/2026-05-08-tier2-parallel-downloads.md`).
Speed work is limited to measured waste.

## Ground rules for the executing session

- Follow the global CLAUDE.md and the project CLAUDE.md, in particular:
  - worktree + `feature/*` branch, one PR per phase or sub-phase;
  - TDD for behaviour changes;
  - the shell/subagent safety rules, which go into every implementer
    dispatch;
  - `PASS`/`FAIL`/`NOT TESTED` reporting;
  - doc-drift check before each code commit.
- Run Python as `/Users/victorbrilon/Code/kv-downloader/bin/python` from inside
  the worktree. Worktrees have no venv of their own.
- **Nothing is deleted without the user's approval** of an evidence table
  (Phase 2). A grep that finds no importer is not proof: check CLI flags,
  `tools/`, tests, docs and the README too.
- Live runs: only via `docs/validation/smoke-test-recipe.md`, and only with
  the user's OK for that run. Downloads hit the user's real account.
- **Stop points** (marked ⏸) need the user's decision before continuing. Don't
  work around them.

## Review gates

**A major change** is any of:
- changes download, fallback, retry or file-finalisation behaviour;
- deletes a module, CLI flag or tool;
- changes the legacy Selenium path's structure or timeouts;
- touches more than ~3 files of non-mechanical logic.

Ruff safe auto-fixes, docs and test-only changes are not major.

Every **major** change passes two gates, with no exceptions:

1. **Adversarial plan review before implementing**, exactly as in
   `~/.claude/docs/adversarial-plan-review.md`:
   - The reviewer is a **more capable model**: `Agent(model: "fable",
     subagent_type: "general-purpose")`, else Opus, never a cheaper tier.
   - Steps: a comprehension check first (once); the brief with the
     authoritative sources and the auto-reject rule; split by concern when the
     phase has several independent tasks; re-verify every finding yourself and
     reject any you can disprove, with evidence; one re-review via
     `SendMessage`, then stop.
   - Report accepted and rejected findings to the user.
2. **Code review after implementing:** `superpowers:requesting-code-review`
   with the reviewer on `model: "fable"` (else Opus). Fix Critical and
   Important findings, re-review once via `SendMessage`, and record any
   remaining trade-offs in `docs/known-issues.md`.

Non-major changes get the global CLAUDE.md § Code Review call (review or
skip, stated in one line).

## Phase 0: baseline, and review this plan

1. Run the adversarial review on **this plan** (gate 1 procedure, split by
   concern: design / structure / implementation readiness). Fold accepted
   findings into this file, then continue.
2. Record the baseline in this file's appendix. Re-run each command; don't
   copy the appendix numbers:
   - unit tests;
   - `bin/ruff check . --statistics`;
   - per-file line counts;
   - the last live run's per-track timing (`✅ direct-API: … (basket/render/transfer)`
     lines in `logs/automation.log`; that log is overwritten each run).
3. ⏸ Ask the user whether a live baseline run is wanted now. It needs a song
   to re-download: move one finished song folder to a backup outside
   `~/Dropbox` first, with the user's OK.

## Phase 1: mechanical cleanup (not major)

1. `bin/ruff check . --fix` with **safe fixes only** (no `--unsafe-fixes`).
   Run the tests, and commit as its own PR so the review diff stays readable.
2. Separately, one PR: the 17 `E722` bare `except:` and 18 `F841` unused
   variables, handled one by one.
   - For a bare except, narrow it to the exceptions it really expects, or
     log and re-raise. Never just add `Exception`.
   - If a fix changes behaviour on a download path, treat that one as a
     major change (both gates).
3. Fix the deprecated top-level ruff settings in `pyproject.toml`
   (`select`/`ignore` → `[tool.ruff.lint]`).
4. Remaining `E402` (80): leave them unless a file is touched anyway. Many
   are deliberate `sys.path` setups in tools and tests.

## Phase 2: dead-code and feature inventory (deletions are major)

Build an evidence table for each candidate, with columns: what it is, who
references it (paste the grep command and its output), whether docs or the
README mention it, and a recommendation (keep / archive / delete). Candidates:

- CLI modes `--profile`, `--baseline-test`, `--ab-test`, `--list-baselines`,
  with `packages/utils/baseline_tester.py` (507 lines) and
  `packages/utils/performance_profiler.py` (485 lines). The `@profile_timing`
  decorators are imported across 9 modules, so removal has wide reach.
- `tools/`: 18 Python files (13 top-level, 5 in `inspection/`). Several
  `probe_*` scripts are cited by the cancelled parallel-downloads plan's
  postmortem; that citation is a reason to archive rather than delete.
  Note `tools/probe_script_source.py`'s broken login (`tools/README.md`).
- `tools/README.md` has drifted: it lists 9 inspection scripts, of which only
  2 exist (`inspect_key_controls.py`, `simple_page_test.py`). Three that
  exist are not listed (`debug_track_discovery.py`, `inspect_selectors.py`,
  `verify_solo_button_detection.py`). Fix it in Phase 6, after the decisions.
- `packages/di/`: it **is** used (`karaoke_automator.py:34,90-99`), so the
  question is whether the indirection still pays for itself, not whether it
  is dead.
- `packages/csv_converter/`: used by `tools/csv_to_songs.py` and documented
  in the README, so the default is keep.

⏸ Present the table. The user decides. Approved deletions then go through
both gates, as one plan covering all deletions.

## Phase 3: adversarial correctness review of the critical paths (major)

**Central question for every reviewer:** *can this code report success when
the track is missing, truncated, or holds the wrong audio, or fail silently?*

Scope, split by concern, one reviewer each (more capable model, same
brief and auto-reject rule):

1. **Direct-API:** `packages/download_management/direct_api/`, and
   `karaoke_automator.py` `_download_all_tracks_direct_api`,
   `_download_single_track_direct_api`, the cascade abort, the basket.php
   503 switch, and Fastly challenge handling.
2. **Orchestration:** run/song/track flow, retry tiers, missing-file
   detection (PR #17), the failure summary vs the stats report.
3. **File finalisation:** `packages/file_operations/file_manager.py`
   (rename and cleanup), `.part`/`.crdownload` handling, and naming
   consistency between paths (known gap: the legacy path's `replace('_', ' ')`).
4. **Legacy download:** `packages/download_management/download_manager.py`
   and `packages/track_management/track_manager.py` (solo, detection,
   timeouts).

Brief each reviewer with the past failure classes so they hunt known
shapes: the precount/mapping cascade
(`docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`),
wrong-track audio, 503-shifted audio, reverted renames, Fastly challenge
pages, and stale files fooling detection.

Every finding gets re-verified by the executing session. Rejected findings are
reported with evidence. Accepted ones become either a fix (both gates, TDD,
then a live smoke run with the user's OK) or a `docs/known-issues.md`
entry. ⏸ Show the user the accepted-findings list and the proposed fix order
before fixing.

## Phase 4: decide the legacy Selenium path's role (major; user decides)

Today it is only a fallback: capture failure, the rest of a song after a 503,
or the rest of the run after a Fastly block. It is the slowest and most
fragile path (`docs/known-issues.md`, "Legacy Selenium fallback timeouts
unbounded"). Lay out three options with trade-offs, informed by Phase 3:

1. keep it as is;
2. bound its timeouts and trim it to what the fallbacks need;
3. something simpler.

⏸ The user picks. The pick then goes through both gates.

## Phase 5: efficiency, measured waste only (major if behaviour changes)

1. Measure first: per-track `basket/render/transfer` split from a live
   run's log, and the fixed waits.
   - 24 `time.sleep(` calls; `track_manager.py` has 9, `karaoke_automator.py` 6.
   - `BETWEEN_TRACKS_PAUSE` and other constants in
     `packages/configuration/config.py`.
2. For each wait, find out why it exists (`git log -S`, docs) before
   proposing a change. Some waits pace the server and prevent 503s
   (`docs/investigations/2026-10-13-basket-503-shifted-audio.md`).
3. Propose only changes backed by a measured saving per track or per run,
   each with its rollback. Implement through both gates, then a live
   smoke run.

## Phase 6: docs and wrap-up

- Run the `doc-drift` skill over everything the review changed. Update
  `docs/architecture.md`, the CLAUDE.md test count, and the
  `docs/known-issues.md` entries (delete resolved ones).
- Set this plan's STATUS line (done, or what remains), and run `/handoff`.

## Appendix: facts measured 2026-12-19 (re-measure in Phase 0)

```
$ bin/ruff check . --statistics
118 I001 unsorted-imports | 87 F401 unused-import | 80 E402 import-not-at-top
 48 F541 f-string-missing-placeholders | 18 F841 unused-variable | 17 E722 bare-except
  2 F402 | 1 E741 | 1 F811 | 1 F403
Found 373 errors. [*] 253 fixable with --fix (18 unsafe fixes available)

$ find . -name "*.py" -not -path "./lib/*" -not -path "./.claude/*" -not -path "./bin/*" | xargs wc -l | sort -n | tail
 1177 packages/download_management/download_manager.py
 1144 karaoke_automator.py
  838 packages/file_operations/file_manager.py
  809 packages/track_management/track_manager.py
  662 packages/authentication/login_manager.py
  526 packages/download_management/direct_api/direct_downloader.py
  507 packages/utils/baseline_tester.py
  485 packages/utils/performance_profiler.py
27752 total (including tests and tools)

$ grep -rn "time\.sleep(" --include=*.py karaoke_automator.py packages | wc -l
24   (track_manager.py 9, karaoke_automator.py 6, direct_downloader.py 2, others 1 each)

$ grep -n "add_argument('--" karaoke_automator.py   (flags)
--debug --force-login --clear-session --profile --baseline-test --ab-test
--list-baselines --max-tracks --legacy-selenium-download

$ grep -rln "baseline_tester\|performance_profiler\|profile_timing\|initialize_profiler" --include=*.py karaoke_automator.py packages | grep -v "utils/baseline_tester.py\|utils/performance_profiler.py"
karaoke_automator.py, packages/{track_management/track_manager, configuration/config_manager,
progress/progress_tracker, utils/__init__, file_operations/file_manager, browser/chrome_manager,
download_management/download_manager, authentication/login_manager}.py   (9 files)

$ grep -n "packages.di" karaoke_automator.py
34:from packages.di.factory import create_container_with_dependencies, create_download_manager_factory

$ find tools -type f -name "*.py" | wc -l   (top level: 13, tools/inspection: 5)
18

$ ls tools/inspection/
debug_track_discovery.py inspect_key_controls.py inspect_selectors.py
simple_page_test.py verify_solo_button_detection.py

Unit tests (main @ 3fedb87): 487 passed, 12 deselected, 61 subtests passed
```
