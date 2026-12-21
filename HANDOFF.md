# HANDOFF

Last session: 2026-12-21. It fixed the browser path's filename mismatch for
track names with `_` (PR #57) and, at the user's request, made the end of a
run delete `.leftover` files from complete song folders (`--keep-leftovers`
to keep them; `docs/decisions.md`, "2026-12-21: delete leftovers once the
song is complete"). Detail:
[`docs/handoff-2026-12-21-0015.md`](docs/handoff-2026-12-21-0015.md).

## Next session: start here

There is no in-flight plan and no queued candidate. Read first, in order:
1. `docs/decisions.md`, the last entry ("summary lists only this run's
   set-aside files") and, for context, the four before it.
2. `docs/known-issues.md`: the open, deferred items, for anything the user
   asks about.

Rules to keep in mind:
- Run `git fetch` **before** `EnterWorktree` (its base is the local
  `origin/main` ref), and enter the worktree before the first edit. Keep
  the branch name `EnterWorktree` gives, or a renamed branch is left behind
  (`~/.claude/docs/git-completion.md` § "Worktree traps"). Worktrees have no
  venv: run `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  and `.../bin/ruff check .` from inside the worktree; redirect test
  output to a file. Ruff is at 0 findings: keep it there.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER`
  (`docs/architecture.md` § "Testing & regressions").
- `tests/run_tests.py` is live in every mode but `--unit-only`; don't run
  it as a check.
- Behaviour changes to the download, retry or Selenium code merge only
  after a live smoke run (`docs/decisions.md`, 2026-12-19 #1). Live runs
  follow `docs/validation/smoke-test-recipe.md` (mind its YAML shape); they
  need no per-run OK (`docs/decisions.md`, "standing OK for live smoke
  tests").
- Don't propose disguising requests to get past Fastly's bot check, and
  don't poll site endpoints repeatedly
  (`docs/site-flow/2026-10-13-fastly-bot-challenge.md`, "Known gaps").
- Never run git in the primary checkout. Command lines for the user carry
  no `#`; `sudo` can't go through the `!` prefix.

Next actions:
1. Ask the user whether there are new songs to download. If yes, first run
   the rename-revert confirm-cause procedure (the user starts
   `fs_usage` with `sudo` in iTerm):
   `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause": that run **must use `--keep-leftovers`**,
   or the leftovers it needs as evidence are deleted. It downloads into the
   real folder (new songs only). In its log and summary, look for and
   report: `transfer passed the 90s deadline` and long `transfer` times on
   `✅ direct-API` lines (`docs/known-issues.md`, "Slow direct-API MP3
   transfers"), and the `📦 LEFTOVERS KEPT` list. The first real run
   without the flag is the first real check of the cleanup: report its
   `🗑️ DELETED` list.
2. Otherwise, ask the user what to work on next; open items are in
   `docs/known-issues.md`, and the last session's ranking of them is in
   the dated handoff § "Unresolved". Check `docs/plans/` for cancelled
   approaches before designing anything.

## Repo state

- `main` at the merge of this handoff's PR; the tree is clean. The
  primary checkout lags at `1e16355` (several PRs behind); the user pulls
  it when they want it current. Merged local branches remain there for the
  user to delete (listed in the dated handoff).
- Last verification: **PASS** unit tests 682 passed / 11 deselected (in a
  worktree); **PASS** ruff (0); **PASS** smoke
  (`docs/validation/2026-12-21-leftover-cleanup-smoke.md`: *Fortunate Son*,
  7/7 by the browser after a Fastly challenge, both planted leftovers
  deleted, audio PASS). *Fortunate Son* is now remembered at
  key 0 on the site.
- No leftover worktrees besides this session's, removed at the end.

## Blocked / waiting

- Rename-revert cause: waits on the user's next real batch with the
  `fs_usage` capture.
- MP3 deadline effect: waits on a real run that hits a slow transfer.
- Fix 5 (F7) and a shorter miss wait: parked by decision ("no more 503
  experiment rounds for now"). Browser runs keep logging `🔎 Click record`
  lines; a miss with no basket.php request at all would be new evidence
  worth reporting.
