# HANDOFF

Last session: 2026-12-20 (no dated archive: state only). It picked the
legacy path's role (Phase 4, option 2) and built and merged **Phase 4
step 1, browser file identity, in PR #38**. Gates 1 and 2 ran, plus two
smoke runs. Why: `docs/decisions.md`, "2026-12-20: the legacy Selenium path's
role (Phase 4)" and "2026-12-20: browser path file identity (Phase 4 step 1)".

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules, Review gates, then Phase 4.
2. `docs/decisions.md`, the two Phase 4 entries above (item 7 of the
   second says what step 2 owns).
3. [`docs/known-issues.md`](docs/known-issues.md): "Legacy Selenium
   fallback timeouts unbounded", "Browser file-identity limits (Phase 4
   step 1)" and "First browser download click can get no dialog".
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
1. **Phase 4 step 2: bound the browser path's timeouts.** Scope: the
   known-issues "timeouts unbounded" fix sketch, F33 (start detection fires
   on any audio file, including a stray), a bounded wait for a late render
   after a failed browser track, and the first-click miss. Plan it
   (writing-plans), gate 1, build, gate 2, one smoke run.
2. Then step 3: deletions, each with an evidence table and the user's OK.
3. **Standing follow-up the user asked for:** when a Fastly CAPTCHA next
   appears and the user solves it, run a scratch-folder direct-API smoke
   at once (clearance lasts ~1 h). The user tells you when.
4. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` includes PR #38 (Phase 4 step 1).
- Last verification (step 1 branch):
  - **PASS:** unit tests, 661 passed / 11 deselected.
  - **PASS:** ruff on touched files (no new findings).
  - **PASS:** gate 1 (with re-review) and gate 2 (two Important findings
    fixed test-first).
  - **PASS:** smoke A and B, *Fortunate Son* browser-only at 0 and −1
    (`docs/validation/2026-12-20-phase4-step1-smoke.md`).
  - **NOT TESTED:** direct-API live (Fastly).

## Blocked / waiting

- Direct-API live check: waits for a run where Fastly doesn't challenge
  the direct path. That run also calibrates `tools/audio_check.py`'s `LOW`
  floor.
- The rename-revert cause waits on the user downloading new songs while
  running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment.
