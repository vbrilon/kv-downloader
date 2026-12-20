# HANDOFF

Last session: 2026-12-20 → archive [`docs/handoff-2026-12-20-0218.md`](docs/handoff-2026-12-20-0218.md)
(Phase 3 fix 2 built and through both review gates on PR #34, **not merged:
waits for a live smoke run**).

## Next session: start here

Read first, in order:
1. [`docs/handoff-2026-12-20-0218.md`](docs/handoff-2026-12-20-0218.md): where
   fix 2 is, the executor's calls the user hasn't seen, and what the smoke run
   should look at.
2. PR #34 (`gh pr view 34`), whose body lists those calls first. The plan and
   design are on its branch: `docs/plans/2026-12-20-direct-api-safety{-design,}.md`.
3. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules, Review gates and Phase 3.
4. [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md),
   before any live run.

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest` and `.../bin/ruff`
  from inside the worktree.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER`. Under
  pytest, even in a worktree, it resolves to the user's real library
  (`docs/architecture.md` § "Testing & regressions").
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Live runs follow `docs/validation/smoke-test-recipe.md` only, and need one
  user OK that names the song. Use scratch-folder mode for re-downloads.
- Don't propose disguising requests to get past Fastly's bot check.
- Anything printed after a song can fail must stop the progress display
  first (`docs/architecture.md` § "End of run").
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Ask the user three things in one message:**
   - whether they accept the executor's calls in PR #34 (listed in the
     dated handoff § "Executor's calls");
   - which song to smoke for PR #34;
   - whether they have new songs to download. If yes, first run the
     rename-revert confirm-cause procedure
     (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
     § "How to confirm the cause", steps 1–5) and act on its result as that
     doc says.
2. **If they reject a call:** change it on the PR #34 branch, using TDD as
   the plan does, and run gate 2 again on the changed part.
3. **Smoke PR #34:** scratch-folder mode, with the code under test taken
   from a worktree checked out at `feature/fix2-direct-api-safety`. Report
   PASS/FAIL/NOT TESTED for each criterion in the dated handoff § "What the
   smoke run should look at". Fastly may challenge the direct path again; if
   so, mark direct-API NOT TESTED live.
4. **On a pass:**
   - delete the plan and design from the branch;
   - set the review plan's STATUS to "fix 2 merged" on the branch;
   - merge PR #34;
   - fast-forward the primary checkout;
   - remove the worktree.
5. Then do Phase 3 fixes 3 and 4 in the findings doc's order
   (`docs/investigations/2026-12-19-codebase-review-findings.md` § "Proposed
   fix order"), with the same process (dated handoff
   `docs/handoff-2026-12-20-0119.md` § "How fix 1 was run").

## Repo state

- `main` at this handoff's docs merge, after `54690f2`. The primary checkout
  is clean.
- **PR #34** (`feature/fix2-direct-api-safety`, head `98a46f6`) is open and
  not merged. Its last verification:
  - **PASS:** unit tests, 569 passed / 11 deselected.
  - **PASS:** ruff.
  - **PASS:** gates 1 and 2.
  - **NOT TESTED:** live smoke run.
- Worktree `.claude/worktrees/fix2-direct-api-safety` exists. It is on the
  docs branch of this handoff; switch it back to
  `feature/fix2-direct-api-safety`, or add a fresh worktree for that branch.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- PR #34 waits for the user's smoke OK and for their review of the
  executor's calls.
- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on a direct-API
  scratch-folder re-download.
- Fix 5 (F7) waits on an experiment. Fix 6 (legacy path) waits on the
  Phase 4 keep-or-delete decision.
