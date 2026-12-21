# HANDOFF

Last session: 2026-12-20. It finished Phases 4 and 5 of the review plan,
found that a browser "no dialog" miss is a basket.php 503, ran a first 503
experiment and a direct-API smoke. Detail:
[`docs/handoff-2026-12-20-2252.md`](docs/handoff-2026-12-20-2252.md).

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, the "Done when" list (near the top), Ground rules,
   Review gates, then "Phase 6: docs and wrap-up".
2. The `doc-drift` skill (`~/.claude/skills/doc-drift/SKILL.md`): Phase 6
   runs it over everything the review changed.
3. [`docs/handoff-2026-12-20-2252.md`](docs/handoff-2026-12-20-2252.md):
   which docs the last session changed (PRs #43–#47).

Rules to keep in mind:
- Enter a worktree on a `feature/*` (or `docs/*`) branch **before the first
  edit**. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  and `.../bin/ruff` from inside the worktree; redirect test output to a
  file.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER` (both
  `packages.configuration.config.DOWNLOAD_FOLDER` and the package re-export
  `packages.configuration.DOWNLOAD_FOLDER`; `docs/architecture.md` §
  "Testing & regressions").
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- **Never run git in the primary checkout.** The plan's "Done when" asks
  for tests there after `git -C <primary> pull --ff-only`: ask the user to
  update the primary themselves, or to waive that line.
- Deleting anything (module, function, flag, tool, doc) needs the user's
  OK at a ⏸ (plan Ground rules). Resolved known-issues entries are deleted
  as part of Phase 6, per the plan.
- In `docs/decisions.md`, append; never rewrite an entry.
- Live runs follow `docs/validation/smoke-test-recipe.md` only. Standing OK
  (2026-12-20): any song in `songs.yaml`, scratch-folder mode. Phase 6 is
  docs work and should need none.
- Don't propose disguising requests to get past Fastly's bot check, and
  don't poll site endpoints repeatedly
  (`docs/site-flow/2026-10-13-fastly-bot-challenge.md`, "Known gaps").
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Phase 6**, per the plan section:
   - doc-drift over the review's changes: README (CLI flags; `python
     csv_to_songs.py` should be `tools/csv_to_songs.py`),
     `docs/architecture.md`, `tools/README.md` (lists 9 inspection scripts,
     only 2 exist), the CLAUDE.md test count (651) and doc index,
     `docs/known-issues.md` (delete resolved entries);
   - record the remaining ruff codes (now 16 E402, 3 E722 in
     `download_manager.py`, 1 E741): a known-issues entry or a per-file
     ignore in `pyproject.toml`, with the reason. The "Done when" list
     wants E722 closed in `download_manager.py`: check whether those 3
     are in code Phase 3/4 touched, and propose (⏸) fixing or recording;
   - walk the "Done when" list item by item, with PASS/FAIL/NOT TESTED;
   - write the outcome to `docs/decisions.md`; fix every live link from
     `grep -rn REVIEW_PLAN docs/ *.md` (leave `docs/handoff-*` alone);
     then, with the user's OK, delete the plan and run `/handoff`.
2. Phase 6 small fixes (code, one PR, TDD): one try/except wraps the whole
   partial scan in `_check_for_in_progress_downloads`, so one unreadable
   file hides all partials; the readiness warning prints a raw float
   (`within 29.899556708987802s`).
3. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` at the merge of PR #47 (this handoff). The last session's worktree
  `.claude/worktrees/fix2-direct-api-safety` is detached at `main`, clean;
  the user may remove it. The primary checkout lags `main`.
- Last code verification (PR #45): **PASS** unit tests 651 passed / 11
  deselected; **PASS** ruff (20 findings, none new); **PASS** smoke and
  audio (browser: *Tush*, *Plush*, *One Way Or Another*; direct-API:
  *Fortunate Son* 7/7).
- **NOT TESTED live:** stall (unit-tested); a `show_progress=False` run
  (unit-tested).

## Blocked / waiting

- Rename-revert cause: waits on the user's next real batch with the
  `fs_usage` capture.
- Fix 5 (F7) and a shorter miss wait: parked by decision
  (`docs/decisions.md`, "no more 503 experiment rounds for now"). Browser
  runs keep logging `🔎 Click record` lines; a miss with no basket.php at
  all would be new evidence worth reporting.
