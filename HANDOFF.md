# HANDOFF

Last session: 2026-12-19 → archive [`docs/handoff-2026-12-19-2214.md`](docs/handoff-2026-12-19-2214.md)

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, then Ground rules, Review gates and Phase 2.
2. [`docs/decisions.md`](docs/decisions.md): the review ground rules the
   user approved.
3. Only if the user has new songs:
   [`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`](docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md)
   § "How to confirm the cause".

Rules to keep in mind:
- Work in a worktree on a `feature/*` branch; worktrees have no venv or
  `.env`. Run `/Users/victorbrilon/Code/kv-downloader/bin/python` and
  `.../bin/ruff` from inside the worktree.
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Honour the plan's ⏸ stop points. Nothing is deleted without the user's
  approval of the Phase 2 evidence table.
- `sudo` can't go through the `!` prefix: the user runs `fs_usage` in iTerm.
  Command lines for the user carry no `#`.

Next actions:
1. **Ask the user whether they have new songs to download now.**
   - **Yes:** run the confirm-cause procedure first (investigation doc above,
     steps 1–5). Then act on the result:
     - Dropbox did the renames: the prevention fix goes through Phase 3
       concern 3's fix flow (both gates, TDD, smoke).
     - Another process, or no leftovers: record it in the investigation doc.
     - Recover any leftover track as in that doc's § "Recovery used".
   - **No:** keep this item first here for their next batch, and go on.
2. **Start Phase 2.** Ask the user which of `--profile`, `--baseline-test`,
   `--ab-test` and `--list-baselines` they still use.
3. Build the evidence table in
   `docs/investigations/YYYY-MM-DD-dead-code-inventory.md`, with its
   CLAUDE.md index line in the same commit. Its rows and columns are defined
   in the plan's Phase 2 section.
4. ⏸ Present the table and wait for the user's decisions. Record them in
   `docs/decisions.md`. Approved deletions go through both gates as one plan
   and one PR, with a live smoke run (Phase 2 says why).
5. At the end of the phase, update the plan's STATUS line.

## Repo state

- Branch `main`, HEAD is this handoff's merge commit (after `294ffbb`, PR
  #24). The tree was clean at handoff.
- Last verification: unit tests PASS (514 passed, 12 deselected, main @
  `294ffbb`). `ruff check .` reports 93 errors, all deferred by the plan.
  No live run this session.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on the first
  scratch-folder smoke run (`docs/validation/smoke-test-recipe.md`
  § "Audio check").
