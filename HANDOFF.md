# HANDOFF

Last session: 2026-12-20. It finished the review plan's Phase 4: browser
path file identity, time limits and dead-code deletions (PRs #38–#40,
detail in [`docs/handoff-2026-12-20-2129.md`](docs/handoff-2026-12-20-2129.md)),
then removed `packages/di/` (PR #43) and did Phase 5: measured the
browser path and made its folder poll 0.5 s
([`docs/baselines/2026-12-20-browser-path-phase5.md`](docs/baselines/2026-12-20-browser-path-phase5.md)).
Last, a click recorder found that a "no dialog" miss was a basket.php 503,
not a lost click (`docs/known-issues.md`, "First browser download click can
get no dialog"), and a first 503 experiment plus a direct-API smoke ran
(`docs/investigations/2026-12-19-basket-503-hypotheses.md`, "Experiment 1").

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules (deletions need the user's OK at a ⏸;
   list each candidate's helpers too), Review gates.
2. The plan's "Phase 6: docs and wrap-up" section and its "Done when"
   list.
3. [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md),
   before any live run.

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  and `.../bin/ruff` from inside the worktree; redirect test output to a
  file.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER` (both
  `packages.configuration.config.DOWNLOAD_FOLDER` and the package re-export
  `packages.configuration.DOWNLOAD_FOLDER`); under pytest it resolves to the
  user's real library (`docs/architecture.md` § "Testing & regressions").
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Live runs follow the smoke recipe only. The user's standing OK
  (2026-12-20): any song in `songs.yaml`, scratch-folder mode.
- Don't propose disguising requests to get past Fastly's bot check. Waiting
  doesn't unblock the fast path either
  (`docs/site-flow/2026-10-13-fastly-bot-challenge.md`, "Clearance").
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Phase 6** of the review plan (doc-drift over the review's changes,
   "Done when" list, outcome to `docs/decisions.md`, delete the plan).
2. Small fixes for Phase 6: one try/except wraps the whole partial scan in
   `_check_for_in_progress_downloads`; the readiness warning prints a float.
3. **503 experiment, round 2** (only if the user wants it): the first round
   caught one 503 (late render done within 30 s, right audio) but its
   polling triggered Fastly's challenge. Design and cost: hypotheses doc,
   "Experiment 1". Ask before any live run.
4. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` after the click-recorder PR; the primary checkout may lag (don't
  run git there).
- Last verification (click recorder): **PASS** unit tests 651 passed / 11
  deselected; **PASS** ruff (no new findings); **PASS** review (3 Important
  fixed); **PASS** smoke, *Tush* 10/10, *Plush* 10/10, *One Way Or Another*
  11/11 browser-only, audio PASS on all.
- Direct-API live: **PASS** 2026-12-20, *Fortunate Son* 7/7, audio 7/7
  (`docs/validation/2026-12-20-direct-api-smoke.md`). Stop-after-3 ran
  live once (the experiment, *Just A Girl*).
- **NOT TESTED live:** stall (unit-tested); a `show_progress=False` run
  (unit-tested).

## Blocked / waiting

- The missed-dialog wait (~90 s per miss): the one recorded miss was a
  basket.php 503, so the wait protects against a late render and stays.
  Shortening it needs fix 5's experiment (when does a 503'd render
  finish?). Every browser run now logs `🔎 Click record` lines: check
  misses for `→ 503` vs no basket.php at all.
- The rename-revert cause waits on the user downloading new songs while
  running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment
  (`docs/investigations/2026-12-19-basket-503-hypotheses.md`).
