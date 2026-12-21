# HANDOFF

Last session: 2026-12-20 (no dated archive: state only). It built and
merged **fix 4 (mixer state after reload: F9, F19, keyed-song folders) in
PR #37**, with both gates and two smoke runs. Why: `docs/decisions.md`,
"2026-12-20: mixer state after reload (Phase 3 fix 4)". Fixes 1–3 are in
the review plan's STATUS line.

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules, Review gates, then Phase 4.
2. [`docs/investigations/2026-12-19-codebase-review-findings.md`](docs/investigations/2026-12-19-codebase-review-findings.md)
   § "Proposed fix order" items 5–6 and § "Feed for Phase 4".
3. [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md),
   before any live run.

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest` and `.../bin/ruff`
  from inside the worktree.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER` (both
  `packages.configuration.config.DOWNLOAD_FOLDER` and the package re-export
  `packages.configuration.DOWNLOAD_FOLDER`); under pytest it resolves to the
  user's real library (`docs/architecture.md` § "Testing & regressions").
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Live runs follow the smoke recipe only. The user's standing OK
  (2026-12-20): any song in `songs.yaml`, scratch-folder mode.
- The site remembers a song's key across page loads
  (`docs/site-flow/2026-05-09-mixer-state-capture.md` § "Live check, fix 4").
  The code now sets key 0 explicitly; don't remove that.
- Don't propose disguising requests to get past Fastly's bot check.
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Phase 3 has no runnable fix left.** Fix 5 (F7) waits on the live
   experiment in
   [`docs/investigations/2026-12-19-basket-503-hypotheses.md`](docs/investigations/2026-12-19-basket-503-hypotheses.md)
   ("Experiment"); fix 6 waits on Phase 4. Ask the user which comes first:
   - **Phase 4**: lay out the legacy-path options (plan § Phase 4) for the
     user to pick (⏸). Its answer also decides fix 6.
   - **The F7 experiment**: a scratch-folder smoke with a diagnostic mode.
     It needs a run where Fastly doesn't challenge the direct path.
2. Ask the user whether they have new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` includes PR #37 (fix 4).
- Last verification (fix 4 branch):
  - **PASS:** unit tests, 608 passed / 11 deselected.
  - **PASS:** ruff on touched files (no new findings).
  - **PASS:** gates 1 and 2, each with one re-review.
  - **PASS:** smoke A, *Fortunate Son* at +2 with a forced page refresh:
    folder `Fortunate Son (+2)`, 7/7, every server filename ends in `+2`.
  - **PASS:** smoke B, same song at key 0: the page opened at the
    remembered +2, was clicked down to 0, 7/7, audio match 7/7 against the
    library copy.
  - **NOT TESTED:** direct-API live. In B, capture failed after the key
    change (`docs/known-issues.md` § "Mixer state limits (fix 4)", last
    item), and A was keyed, which always uses the browser.

## Blocked / waiting

- Direct-API live check: waits for a run where Fastly doesn't challenge
  the direct path. That run also calibrates `tools/audio_check.py`'s `LOW`
  floor.
- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment; fix 6 (legacy path) waits on the
  Phase 4 decision.
