# HANDOFF

Last session: 2026-12-19 → archive [`docs/handoff-2026-12-19-2127.md`](docs/handoff-2026-12-19-2127.md)

## Next session: start here

Read first, in order:
1. [`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`](docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md),
   especially § "How to confirm the cause".
2. `docs/known-issues.md`, entry "Finished tracks can revert to temp names"
   (detection gaps and the prevention sketch).

Rules to keep in mind:
- Work in a worktree on a `feature/*` branch; the repo-root venv is shared.
  Run `/Users/victorbrilon/Code/kv-downloader/bin/python` from inside the worktree.
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- `sudo` can't go through the `!` prefix: the user runs `fs_usage` in iTerm
  and tells you when it's done. Command lines for the user carry no `#`.

Next actions:
1. **Before anything else, run the confirm-cause procedure with the user.**
   (They asked for this to happen at the start of the next session.)
   Ask whether they have **new** songs to download now. Finished songs are
   skipped and won't show anything.
   - **Yes:** confirm `songs.yaml` lists them. Give them steps 1–3 of
     § "How to confirm the cause" (capture in window A, download in window B,
     wait ~60 s, Ctrl-C). When they report back, do steps 4–5: list leftovers,
     read the failure summary, and find the process that renamed each leftover
     back in `~/kv_fs_usage.txt`.
   - **No:** remind them to do it with their next batch, and keep this item
     first in HANDOFF.md.
2. **Act on the result:**
   - `Dropbox` did the renames: plan the prevention fix (known-issues
     "Prevention, still open"). It counts as a major change, so it goes
     through both review gates in the review plan (action 4), then TDD, then
     a live smoke test (`docs/validation/smoke-test-recipe.md`).
   - Another process: record it in the investigation doc and rethink.
   - No leftovers: note the clean run in the investigation doc and repeat
     next batch.
   - Either way, record the outcome in the investigation doc.
3. If any track was named in the failure summary or left a temp file,
   recover it as in that doc's § "Recovery used": compare its size with the
   logged byte count or the sibling tracks, rename it, and run the
   duplicate-audio scan.
4. **Execute the codebase review plan:**
   [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md).
   Start with its Phase 0 (an adversarial review of the plan itself). It
   doesn't depend on action 1: if the user has no new songs, go straight
   here. Honour its ⏸ stop points, and send every major change through its
   two gates (adversarial plan review and code review, both on Fable, else
   Opus).

## Repo state

- Branch `main`; HEAD is this handoff's merge commit, after `3fedb87`
  (PR #17). The tree was clean at handoff.
- Last verification: unit tests PASS (487 passed, on main after PR #17).
  `bin/ruff check .` reports 373 errors, all pre-existing. Live: a 6-song
  download on 2026-12-19, all songs complete after a manual recovery.
- Venv: Python 3.14.11 (Homebrew `python@3.14`), latest dependency pins.

## Blocked / waiting

- Confirming the cause (and so the prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
