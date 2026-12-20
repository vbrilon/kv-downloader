# Plan: remove the write-only session file and `--clear-session`

Parent: [`docs/plans/2026-12-19-REVIEW_PLAN.md`](2026-12-19-REVIEW_PLAN.md)
(the Phase 2 follow-up). Evidence: `docs/known-issues.md` § "Leftovers from
the Phase 2 deletions". Approval: the user, 2026-12-19, asked to delete
"the unused code" and chose to delete `--clear-session` too. The decision
is recorded in `docs/decisions.md` in this PR. Delete this plan when the
PR lands.

## Why

`LoginManager.save_session` pickles cookies and storage to
`.cache/session_data.pkl` after every login. Nothing reads the file: the
reader, `load_session`, was never called in production, and PR #27
deleted it. Login persists through Chrome's own profile
(`chrome_profile/`, `login_with_session_persistence`).

`--clear-session` only deletes that file (`LoginManager.clear_session`),
so it never logged anyone out. `SESSION_MAX_AGE_SECONDS` has been
unreferenced since #27. **Runtime effect:** login no longer writes the
pickle, and its log line "💾 Session data saved to …" disappears. Nothing
else changes: login success or failure, return values and the
Chrome-profile check are untouched.

## Steps (one commit, `refactor: remove write-only session file and --clear-session`)

Work in the worktree
`/Users/victorbrilon/Code/kv-downloader/.claude/worktrees/session-file-removal`,
branch `feature/remove-session-file`, with
`P=/Users/victorbrilon/Code/kv-downloader/bin`. Line numbers are as of
`cba4726`; find each target by its content.

1. `packages/authentication/login_manager.py`:
   - delete `save_session` (≈365-417) and `clear_session` (≈419-428);
   - delete the two `self.save_session()` calls and the comment line
     above each: in `login()` (≈358-359) and in
     `login_with_session_persistence` (≈456-457, "Still save session data
     for our tracking");
   - in `__init__` (≈30-44), remove the `session_file` parameter, its
     docstring line, `self.session_file`, and the `mkdir` of its parent;
   - remove imports that become unused (`pickle`, and `Path`/`time` if
     ruff `F401` says so).
2. `packages/configuration/config.py`: delete `SESSION_MAX_AGE_SECONDS`
   (≈61) and its re-export, if one exists, in
   `packages/configuration/__init__.py`.
3. `karaoke_automator.py`: delete the `--clear-session` `add_argument`
   and the `if args.clear_session:` block (≈955-963). Check the
   `--force-login` help text ("instead of using saved session") still
   reads true. Chrome's session is a saved session, so it can stay.
4. Tests:
   - `tests/unit/test_authentication.py`:
     - delete `test_initialization_with_custom_session_file` and the test
       at ≈53-57 that creates the session directory;
     - in `test_initialization_with_default_session_file` (≈35-41),
       delete the `session_file` assertion. If nothing is left, delete
       the test;
     - delete the `TestSessionPersistence` tests of `save_session`
       (≈343-390: `test_save_session_creates_file`,
       `test_save_session_logging`) and that class's `session_file`
       setUp and tearDown. Delete the class if it is then empty;
     - remove the `@patch.object(LoginManager, 'save_session')` decorator
       and its mock parameter (≈281), and the two
       `with patch.object(self.manager, 'save_session'):` wrappers (≈304,
       ≈329), dedenting their bodies. Keep those tests: they cover
       `login()`;
     - the integration class at ≈478-490: drop the `session_file`
       argument, setUp and tearDown lines.
   - `tests/unit/test_session_persistence.py::test_session_workflow`:
     keep it, since it covers `login_with_session_persistence`. Construct
     `LoginManager(mock_driver, mock_wait)` with no temp file, drop the
     `save_session` stubs and assertions (≈40-42, 55, 61, 66), and drop
     the temp-file setup and cleanup.
   - `tests/conftest.py:372`: drop the `save_session` mock line.
   - `tests/unit/test_cli_arguments.py` builds its own copy of the parser:
     - remove `--clear-session` from it;
     - delete `test_clear_session_argument` and
       `test_clear_session_execution`;
     - remove `clear_session` assertions and the combinations that pass
       `--clear-session` from `test_no_arguments`, `test_debug_argument`,
       `test_force_login_argument`, `test_multiple_arguments`,
       `test_all_arguments`, `test_argument_combinations` and
       `test_argument_processing_flow`.
5. Docs:
   - `README.md`:
     - remove the `--clear-session` usage (≈105, ≈218) and the
       troubleshooting bullet (≈255);
     - in § "Session Persistence", delete the "Session Data" paragraph
       (≈221) and keep the Chrome-profile description;
   - `CLAUDE.md:27`: drop "+ session cache in `.cache/session_data.pkl`"
     from the Auth line;
   - `docs/validation/smoke-test-recipe.md:20`: drop `.cache/` from the
     cwd-relative list;
   - `docs/known-issues.md` § "Leftovers from the Phase 2 deletions":
     delete the `SESSION_MAX_AGE_SECONDS` and `save_session` bullets and
     the matching part of the fix sketch. Keep the bare-`except` and
     live-test bullets;
   - `docs/decisions.md`: add the entry "2026-12-19: remove the
     write-only session file and `--clear-session`" (what, why, and that
     the user chose it);
   - leave `.gitignore`'s `.cache` and `session_data.pkl` lines alone:
     they keep files already on disk out of git.

## Gate (PASS criteria)

- `grep -rnw -e save_session -e clear_session -e SESSION_MAX_AGE_SECONDS -e session_file packages karaoke_automator.py tests tools --exclude-dir=archive`
  prints nothing;
- `grep -rn -e '--clear-session' -e 'session_data' packages karaoke_automator.py tests tools README.md CLAUDE.md docs/validation docs/architecture.md --exclude-dir=archive`
  prints nothing;
- the unit suite (`$P/python -m pytest tests/unit/ -q`, baseline at
  `cba4726`: 482 passed, 11 deselected) and the regression suite (1
  passed) have zero failures. The commit body lists every removed test id
  with its reason;
- `$P/ruff check` on the touched files adds no new codes, and
  `$P/ruff check . --statistics` has no count above `cba4726`'s;
- `$P/python karaoke_automator.py --help` exits 0 without
  `--clear-session`;
- live check, with the user's OK: one smoke run per
  `docs/validation/smoke-test-recipe.md`. The login code is Selenium glue
  (project CLAUDE.md), so PASS is the recipe's Pass bullets, the log
  shows a successful login, and there is no "Session data saved" line.
