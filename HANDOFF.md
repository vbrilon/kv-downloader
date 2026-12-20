# HANDOFF

Last session: 2026-12-20 (Phase 3 fix 1 merged, PR #32). Earlier archive:
[`docs/handoff-2026-12-19-2331.md`](docs/handoff-2026-12-19-2331.md)

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, then Ground rules, Review gates and Phase 3.
2. [`docs/investigations/2026-12-19-codebase-review-findings.md`](docs/investigations/2026-12-19-codebase-review-findings.md)
   § proposed fix order: fix 2 (direct-API safety) is next.
3. [`docs/decisions.md`](docs/decisions.md): the review ground rules, the
   Phase 3 outcome (a changed key is a separate download, fix 4) and the
   2026-12-20 honest-reporting entry.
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
2. **Phase 3 fix 2 (direct-API safety)**, from the findings doc: brainstorm
   (short design, user approval), plan, gate 1 adversarial review, TDD
   inline, gate 2 review, smoke run (user names the song), PR, merge. Fix 2
   also takes F2's wrapping of raw `requests` errors as direct-API failures.
3. Fix 1's deferred minors (summary printed twice on the console, Tier 2
   "not retried" label, stale `download_time`, and others) are listed in
   PR #32; none is tracked yet. Raise them with the user before fix 2.

## Repo state

- Branch `main` at PR #32's merge (fix 1, honest end-of-run reporting).
- Last verification (PR #32 branch):
  - **PASS:** unit tests, 521 passed / 11 deselected.
  - **PASS:** ruff on touched files, no new errors (22 E402, 1 E741).
  - **PASS:** live smoke run of *Fortunate Son* in a scratch folder: 7/7,
    exit 0, audio match and dupes PASS, one Tier 1 retry succeeded.
  - **NOT TESTED live:** direct-API downloads. Fastly challenged them
    again, so all tracks went through the browser.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on a direct-API
  scratch-folder re-download. Browser re-renders scored 1.000
  (`docs/validation/smoke-test-recipe.md` § "Audio check").
