# HANDOFF

Last session: 2026-12-20. It fixed F32, closed F31, added a 90 s deadline
to direct-API MP3 transfers, and found that direct-API can't work at a
changed key (keyed songs stay on the browser). Detail:
[`docs/handoff-2026-12-20-2353.md`](docs/handoff-2026-12-20-2353.md).

## Next session: start here

There is no in-flight plan and no queued candidate. Read first, in order:
1. `docs/decisions.md`, the last four entries (F31/F32, MP3 transfer
   deadline, standing OK for live smoke tests, keyed songs stay on the
   browser).
2. `docs/known-issues.md`: the open, deferred items, for anything the user
   asks about.

Rules to keep in mind:
- Enter a worktree on a `feature/*` (or `docs/*`) branch **before the
  first edit**. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  and `.../bin/ruff check .` from inside the worktree; redirect test
  output to a file. Ruff is at 0 findings: keep it there.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER`
  (`docs/architecture.md` § "Testing & regressions").
- `tests/run_tests.py` is live in every mode but `--unit-only`; don't run
  it as a check.
- Behaviour changes to the download, retry or Selenium code merge only
  after a live smoke run (`docs/decisions.md`, 2026-12-19 #1). Live runs
  follow `docs/validation/smoke-test-recipe.md`; they need no per-run OK
  (`docs/decisions.md`, "standing OK for live smoke tests").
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
   § "How to confirm the cause". Then the real run downloads into the
   real folder (new songs only). In its log, also look for
   `transfer passed the 90s deadline` and long `transfer` times on
   `✅ direct-API` lines (`docs/known-issues.md`, "Slow direct-API MP3
   transfers") and report them.
2. Otherwise, ask the user what to work on next; open items are in
   `docs/known-issues.md`. Check `docs/plans/` for cancelled approaches
   before designing anything.

Live state to know:
- The site remembers *Fortunate Son* at key +2. The next key-0 smoke run on
  it fails direct-API capture once and uses the browser (slower, safe);
  that run resets the key to 0 (`docs/known-issues.md`, "Mixer state
  limits").

## Repo state

- `main` at the merge of this handoff's PR; the tree is clean. The
  primary checkout lags at `1e16355` (several PRs behind); the user pulls
  it when they want it current.
- Last verification: **PASS** unit tests 662 passed / 11 deselected (in a
  worktree); **PASS** ruff (0); **PASS** smoke (PR #53: *Fortunate Son*,
  7/7, audio PASS).
- No leftover worktrees besides this session's, removed at the end.

## Blocked / waiting

- Rename-revert cause: waits on the user's next real batch with the
  `fs_usage` capture.
- MP3 deadline effect: waits on a real run that hits a slow transfer.
- Fix 5 (F7) and a shorter miss wait: parked by decision ("no more 503
  experiment rounds for now"). Browser runs keep logging `🔎 Click record`
  lines; a miss with no basket.php request at all would be new evidence
  worth reporting.
