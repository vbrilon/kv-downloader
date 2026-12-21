# HANDOFF

Last session: 2026-12-20. It finished the review plan's Phase 4: browser
path file identity, time limits and dead-code deletions (PRs #38–#40,
detail in [`docs/handoff-2026-12-20-2129.md`](docs/handoff-2026-12-20-2129.md)),
then removed `packages/di/` in its own PR (smoke:
[`docs/validation/2026-12-20-remove-di-smoke.md`](docs/validation/2026-12-20-remove-di-smoke.md)).

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules (deletions need the user's OK at a ⏸;
   list each candidate's helpers too), Review gates.
2. The plan's "Phase 5: efficiency, measured waste only" section and the
   appendix baseline it measures against.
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
1. **Phase 5** of the review plan (measured waste only; ⏸ before any
   change).
2. Small fixes for Phase 6: one try/except wraps the whole partial scan in
   `_check_for_in_progress_downloads`; the readiness warning prints a float.
3. **Standing follow-up the user asked for:** when a Fastly CAPTCHA next
   appears and the user solves it, run a scratch-folder direct-API smoke
   at once (clearance lasts ~1 h). The user tells you when.
4. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` after the `packages/di/` removal PR; the primary checkout may lag
  (don't run git there).
- Last verification (DI removal): **PASS** unit tests 637 passed / 11
  deselected; **PASS** ruff (no new findings); **PASS** review (no
  Critical/Important); **PASS** smoke, *Fortunate Son* browser-only 7/7,
  audio 7/7.
- **NOT TESTED live:** late-file wait, stall, stop-after-3 (unit-tested);
  direct-API (Fastly); a `show_progress=False` run (unit-tested).

## Blocked / waiting

- Direct-API live check: needs a CAPTCHA solve first (follow-up 3). That
  run also calibrates `tools/audio_check.py`'s `LOW` floor.
- The missed-dialog cause (known-issues, "First browser download click can
  get no dialog"): page ready, click doesn't register; a fix needs a
  missed-vs-good click comparison first.
- The rename-revert cause waits on the user downloading new songs while
  running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment
  (`docs/investigations/2026-12-19-basket-503-hypotheses.md`).
