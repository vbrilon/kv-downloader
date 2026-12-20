# HANDOFF

Last session: 2026-12-20 → archive [`docs/handoff-2026-12-20-0218.md`](docs/handoff-2026-12-20-0218.md)
(fix 2 built). Since then, in the same session, the user accepted fix 2's
executor calls and delegated the rest of the plan: **fix 2 merged (PR #34)
and fix 3 (file safety) merged (PR #36)**, each with both gates and a smoke
run. Why: `docs/decisions.md`, the two 2026-12-20 fix entries.

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules, Review gates and Phase 3.
2. [`docs/investigations/2026-12-19-codebase-review-findings.md`](docs/investigations/2026-12-19-codebase-review-findings.md)
   § "Proposed fix order" item 4 (F9, F19) and item 7's key-change note.
3. How a fix is run: dated handoff `docs/handoff-2026-12-20-0119.md`
   § "How fix 1 was run" (design → comprehension check → three gate 1
   reviewers + one re-review → TDD → gate 2 → smoke → merge).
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
1. **Fix 4 (mixer state after reload: F9, F19, plus "a changed key is a
   separate download")**, the same process as fixes 1–3. It only matters
   with a `key` set or precount off; current `songs.yaml` sets no key, so
   the smoke run needs a scratch one-song YAML with a `key`. Ask the user
   before that run: no finished reference exists at another key, so the
   audio check has nothing to compare against.
2. Ask the user whether they have new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` includes PR #36 (fix 3). The primary checkout may lag `main`: the
  merging session couldn't fast-forward it from its worktree. Run
  `git -C ~/Code/kv-downloader pull --ff-only` if it is clean and on `main`.
- Last verification (fix 3 branch):
  - **PASS:** unit tests, 574 passed / 11 deselected.
  - **PASS:** ruff on touched files.
  - **PASS:** gates 1 and 2.
  - **PASS:** smoke (*Tush*, 10/10, audio match 10/10, planted `.crdownload`
    set aside live). All tracks went via the browser; Fastly challenged
    direct-API.
- Direct-API has **not been exercised live** since fix 2: Fastly
  challenged it right after capture in both smoke runs (2026-12-20).

## Blocked / waiting

- Direct-API live check: waits for a run where Fastly doesn't challenge
  the direct path. That run also calibrates `tools/audio_check.py`'s `LOW`
  floor.
- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Fix 5 (F7) waits on an experiment.
- Fix 6 (legacy path) waits on the Phase 4 keep-or-delete decision. Its
  known-issues notes grew in fix 3 (`docs/known-issues.md` § "Legacy
  Selenium fallback timeouts unbounded").
