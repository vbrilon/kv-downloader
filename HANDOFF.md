# HANDOFF

Last session: 2026-12-19 → archive [`docs/handoff-2026-12-19-2214.md`](docs/handoff-2026-12-19-2214.md)

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, then Ground rules, Review gates and Phase 3.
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
  approval at a ⏸ (inventory: `docs/investigations/2026-12-19-dead-code-inventory.md`).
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
2. **Start Phase 3** (plan § Phase 3): four read-only reviewers on `main`,
   one per concern. Add to their briefs: `final_cleanup_pass` (concern 3,
   handed on by Phase 2) and the 3 bare `except:` left in
   `download_manager.py` (concern 4); see `docs/known-issues.md`
   "Leftovers from the Phase 2 deletions".
3. Record findings in `docs/investigations/YYYY-MM-DD-codebase-review-findings.md`
   (CLAUDE.md index line in the same commit), then ⏸ show the user.

## Repo state

- Branch `main` after PR #27 (Phase 2 deletions) and this status PR.
- Last verification (PR #27 branch): unit 482 passed / 11 deselected,
  regression 1 passed; `ruff check .` 34 errors (no new codes). Live smoke
  ×2 (*Fortunate Son*, scratch folders) PASS, but both went through the
  browser: Fastly challenged direct-API, so direct-API downloads were
  NOT TESTED live.
- Venv: Python 3.14.11 (Homebrew `python@3.14`).

## Blocked / waiting

- The rename-revert cause (and its prevention fix) waits on the user
  downloading new songs while running the `fs_usage` capture.
- Calibrating `tools/audio_check.py`'s `LOW` floor waits on a direct-API
  scratch-folder re-download (browser re-renders scored 1.000;
  `docs/validation/smoke-test-recipe.md` § "Audio check").
