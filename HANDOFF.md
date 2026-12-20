# HANDOFF

Last session: 2026-12-19 → archive [`docs/handoff-2026-12-19-2331.md`](docs/handoff-2026-12-19-2331.md)

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, then Ground rules, Review gates and Phase 3.
2. [`docs/decisions.md`](docs/decisions.md): the review ground rules and
   the Phase 2 outcomes the user approved.
3. [`docs/known-issues.md`](docs/known-issues.md) § "Leftovers from the
   Phase 2 deletions": items Phase 3 must brief its reviewers on.
4. Only if the user has new songs:
   [`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`](docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md)
   § "How to confirm the cause".

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv or `.env`: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python` and `.../bin/ruff`
  from inside the worktree.
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Honour the plan's ⏸ stop points. Phase 3 reviewers are read-only, may run
  unit tests, and never run anything live.
- Live runs only per `docs/validation/smoke-test-recipe.md`, with one user OK
  naming the song.
- Don't propose disguising requests to get past Fastly's bot check. The
  project only detects challenges and hands CAPTCHAs to the user.
- `sudo` can't go through the `!` prefix: the user runs `fs_usage` in
  iTerm. Command lines for the user carry no `#`.

Next actions:
1. **Ask the user whether they have new songs to download now.**
   - **Yes:** run the confirm-cause procedure first (investigation doc
     above, steps 1–5). Then act on the result:
     - Dropbox did the renames: the prevention fix goes through Phase 3
       concern 3's fix flow (both gates, TDD, smoke).
     - Another process, or no leftovers: record it in the investigation doc.
     - Recover any leftover track as in that doc's § "Recovery used".
   - **No:** keep this item first here for their next batch, and go on.
2. **Run Phase 3** (plan § Phase 3): four read-only reviewers on `main`, one
   per concern, with gate 1's reviewer tier (Fable), brief and auto-reject
   rule adapted to code. Each brief carries:
   - the central question;
   - the past failure classes;
   - the concern's named targets. Concern 3 now includes
     `final_cleanup_pass` and the `__main__` `*.crdownload` cleanup.
     Concern 4 includes the 3 bare `except:` in `download_manager.py`.
3. Re-verify every finding yourself. Record each one, with its verdict,
   severity and proposal, in
   `docs/investigations/YYYY-MM-DD-codebase-review-findings.md`, with its
   CLAUDE.md index line in the same commit.
4. ⏸ Show the user the accepted findings and the proposed fix order. Each
   approved fix then gets one plan, both gates, TDD, one PR and a smoke run.
5. At the end of the phase, update the plan's STATUS line.

## Repo state

- Branch `main` at this handoff's merge commit, after `3838df9` (PR #29).
  The tree was clean at handoff.
- Last verification (`main` @ `3838df9`):
  - **PASS:** unit tests, 475 passed / 11 deselected; regression, 1 passed.
  - **PASS:** `ruff check .`, 34 errors, all deferred by the plan.
  - **PASS:** three live smoke runs of *Fortunate Son*.
  - **NOT TESTED live:** direct-API downloads. Fastly challenged them in
    every run, so all tracks went through the browser. See the dated
    handoff.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on a direct-API
  scratch-folder re-download. Browser re-renders scored 1.000
  (`docs/validation/smoke-test-recipe.md` § "Audio check").
