# HANDOFF

Last session: 2026-12-20 → archive [`docs/handoff-2026-12-20-0119.md`](docs/handoff-2026-12-20-0119.md)
(Phase 3 review done, fix 1 honest reporting merged in PR #32).

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, then Ground rules, Review gates and Phase 3.
2. [`docs/investigations/2026-12-19-codebase-review-findings.md`](docs/investigations/2026-12-19-codebase-review-findings.md):
   § proposed fix order, and findings F5, F6, F11, F18, F30 (fix 2) plus
   F2's `requests`-wrapping part.
3. [`docs/handoff-2026-12-20-0119.md`](docs/handoff-2026-12-20-0119.md):
   § "How fix 1 was run" (the process to repeat) and § "Deferred minors".
4. [`docs/decisions.md`](docs/decisions.md): the review ground rules, the
   Phase 3 outcome, and the 2026-12-20 honest-reporting entry.
5. Before touching `direct_api/`:
   [`docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`](docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md).
6. Only if the user has new songs:
   [`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`](docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md)
   § "How to confirm the cause".

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv or `.env`: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest` and
  `.../bin/ruff` from inside the worktree.
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Live runs only per `docs/validation/smoke-test-recipe.md`, with one user OK
  naming the song (scratch-folder mode for re-downloads).
- Don't propose disguising requests to get past Fastly's bot check. The
  project only detects challenges and hands CAPTCHAs to the user.
- Anything printed after a song can fail must stop the progress display
  first (`docs/architecture.md` § "End of run", the trap paragraph).
- `sudo` can't go through the `!` prefix: the user runs `fs_usage` in
  iTerm. Command lines for the user carry no `#`.

Next actions:
1. **Ask the user** two things in one message:
   - whether they have new songs to download now. **Yes:** run the
     rename-revert confirm-cause procedure first (investigation doc above,
     steps 1–5) and act on its result as that doc says. **No:** keep this
     item for their next batch.
   - whether to fold any of fix 1's seven deferred minors (dated handoff
     § "Deferred minors") into fix 2, track them in `docs/known-issues.md`,
     or drop them.
2. **Phase 3 fix 2 (direct-API safety)**: brainstorm a short design and get
   the user's approval, write the plan in `docs/plans/`, run gate 1
   (adversarial plan review), implement inline with TDD, run gate 2 (one
   Fable reviewer on the whole branch), smoke one song live (user names
   it), delete the plan and design, PR, merge, update the review plan's
   STATUS line.
3. Then fixes 3 and 4 in the findings doc's order (fix 4 includes "a changed
   key is a separate download").

## Repo state

- Branch `main` at this handoff's merge commit, after `3a0d453` (PR #32).
  The tree was clean at handoff.
- Last verification (PR #32 branch):
  - **PASS:** unit tests, 521 passed / 11 deselected.
  - **PASS:** ruff on touched files, no new errors.
  - **PASS:** live smoke of *Fortunate Son* (scratch folder): 7/7, exit 0,
    audio match and dupes PASS.
  - **NOT TESTED live:** direct-API downloads. Fastly challenged them in
    every recent run, so all tracks went through the browser.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on a direct-API
  scratch-folder re-download. Browser re-renders scored 1.000
  (`docs/validation/smoke-test-recipe.md` § "Audio check").
- Fix 5 (F7) waits on an experiment; fix 6 (legacy path) waits on the
  Phase 4 keep-or-delete decision.
