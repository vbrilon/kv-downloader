# HANDOFF

Last session: 2026-12-20 (no dated archive: state only). It picked the
legacy path's role (Phase 4, option 2) and merged **Phase 4 step 1
(browser file identity, PR #38)**, **step 2 (browser time limits,
PR #39)** and **step 3 (deletions, PR #40)**, each with reviews and a smoke
run. Why: `docs/decisions.md`, the 2026-12-20 Phase 4 entries.

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules, Review gates, then Phase 4.
2. [`docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md`](docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md)
   § D (`packages/di/`) and
   [`docs/investigations/2026-12-19-dead-code-inventory.md`](docs/investigations/2026-12-19-dead-code-inventory.md) § 4.
3. [`docs/known-issues.md`](docs/known-issues.md): "Legacy Selenium
   fallback timeouts unbounded" (what remains after step 2) and "First
   browser download click can get no dialog".
4. [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md),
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
- Don't propose disguising requests to get past Fastly's bot check.
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Remove `packages/di/`** (approved as its own PR, decision "Phase 4
   step 3 deletions"): build `DownloadManager` from the concrete classes,
   update the 5 test files that wrap `FileManager` in `FileManagerAdapter`,
   delete the DI tests; drop `watchdog` from `requirements.txt` (no
   importer left since step 3). Review, then a browser-only smoke run.
2. Small fixes for Phase 6: one try/except around the whole partial scan;
   the readiness warning prints a float.
3. The missed-dialog clicks now have evidence (known-issues, "First
   browser download click can get no dialog"): page ready, click didn't
   register. A fix needs a comparison of a missed and a good click first.
4. **Standing follow-up the user asked for:** when a Fastly CAPTCHA next
   appears and the user solves it, run a scratch-folder direct-API smoke
   at once (clearance lasts ~1 h). The user tells you when.
5. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` includes PR #40 (Phase 4 step 3).
- Last verification (step 3 branch):
  - **PASS:** unit tests, 674 passed / 11 deselected.
  - **PASS:** ruff (no new findings).
  - **PASS:** review (no behaviour change; renamer checked on ~139k
    filename cases against the old code).
  - **PASS:** smoke, *Fortunate Son* browser-only, 7/7, audio 7/7; 2 missed
    dialogs recovered by retry
    (`docs/validation/2026-12-20-phase4-step3-smoke.md`).
  - **NOT TESTED live:** late-file wait, stall, stop-after-3; direct-API
    (Fastly).

## Blocked / waiting

- Direct-API live check: waits for a run where Fastly doesn't challenge
  the direct path. That run also calibrates `tools/audio_check.py`'s `LOW`
  floor.
- The rename-revert cause waits on the user downloading new songs while
  running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment.
