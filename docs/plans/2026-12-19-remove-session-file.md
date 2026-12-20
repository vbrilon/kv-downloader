# Plan: remove the write-only session file and `--clear-session`

**Parent:** [`docs/plans/2026-12-19-REVIEW_PLAN.md`](2026-12-19-REVIEW_PLAN.md),
a follow-up to Phase 2. **Evidence:** `docs/known-issues.md` § "Leftovers
from the Phase 2 deletions", plus the greps below. **Approval:** the user,
2026-12-19; step 5 records it in `docs/decisions.md`. The plan is deleted
in the last commit on this branch.

## Why

`LoginManager.save_session` pickles cookies and storage to
`.cache/session_data.pkl` after every login, and nothing reads that file.
Login persists through Chrome's own profile (`chrome_profile/`, path set at
`chrome_manager.py:88`). `--clear-session` only deletes that file, so it
never logged anyone out. `SESSION_MAX_AGE_SECONDS` lost its last reader in
PR #27.

Evidence at `cba4726`, with `P=/Users/victorbrilon/Code/kv-downloader/bin`:

```
$ grep -rn -e 'pickle.load' -e 'session_file' -e '\.pkl' --include=*.py packages karaoke_automator.py tools | grep -v tools/archive
packages/authentication/login_manager.py:30,37,41,44   (__init__)
packages/authentication/login_manager.py:409           open(self.session_file, 'wb')   (writer)
packages/authentication/login_manager.py:412           log line
packages/authentication/login_manager.py:422-423       unlink (clear_session)
→ no reader
$ grep -rnE "\.cache" --include=*.py packages karaoke_automator.py tools tests | grep -v archive
packages/authentication/login_manager.py:30, tests/unit/test_authentication.py:41   → nothing else uses .cache/
$ grep -rn SESSION_MAX_AGE_SECONDS packages karaoke_automator.py tests tools
packages/configuration/config.py:61   → definition only, no re-export
$ grep -rn "LoginManager(" packages karaoke_automator.py tools --exclude-dir=archive
karaoke_automator.py:75, :958; tools/probe_track_mapping.py:66   → all 2-argument
```

**Runtime effect:** a login no longer writes the pickle, logs no
"💾 Session data saved" line, and skips its `get_cookies`,
`get_window_size` and three `execute_script` calls. `LoginManager()` no
longer creates `.cache/`. Login results and the Chrome-profile check are
unchanged.

## Baselines at `cba4726`

| Check | Command | Result |
|---|---|---|
| Unit tests | `$P/python -m pytest tests/unit/ -q` | 482 passed, 11 deselected, 60 subtests |
| Regression tests | `$P/python -m pytest tests/regression/ -q` | 1 passed, 2 deselected |
| Lint, whole repo | `$P/ruff check . --statistics` | 34 errors (28 E402, 3 E722, 1 E741, 1 F403, 1 F841) |

## Steps

Work in `/Users/victorbrilon/Code/kv-downloader/.claude/worktrees/session-file-removal`
on branch `feature/remove-session-file`. Line numbers are as of `cba4726`;
find each target by its content. Commits:

1. `refactor: remove write-only session file and --clear-session`, for
   steps 1-5;
2. a last commit deleting this plan.

1. **`packages/authentication/login_manager.py`**
   - Delete `save_session` (365-417) and `clear_session` (419-428).
   - Delete both `self.save_session()` calls, with the comment line above
     each: in `login()` (358-359) and in `login_with_session_persistence`
     (456-457). No block is left empty; a `return True` follows each call.
   - In `__init__` (30-44), remove the `session_file` parameter, its
     docstring line, `self.session_file` and the `mkdir`.
   - Remove the imports that become unused: `pickle`, `time` and `Path`
     (their only uses are lines 41, 371 and 410).
2. **`packages/configuration/config.py`:** delete `SESSION_MAX_AGE_SECONDS`
   (61).
3. **`karaoke_automator.py`:** delete the `--clear-session` `add_argument`
   (944-945) and the `if args.clear_session:` block (955-963), including
   the `LoginManager` import inside it. The `--force-login` help text
   stays: it still calls `login(force_relogin=True)`.
4. **Tests.** Remove the imports each file no longer uses (ruff `F401`).
   - **`tests/unit/test_authentication.py`**
     - Delete `test_initialization_with_custom_session_file` (43-50) and
       the session-directory test (51-59).
     - Rename `test_initialization_with_default_session_file` (35-41) to
       `test_initialization`. Fix its docstring and drop its
       `session_file` assertion.
     - Delete the `TestSessionPersistence` class (334-390): its only
       tests are `test_save_session_creates_file` and
       `test_save_session_logging`.
     - For the test at 280-292: drop the
       `@patch.object(LoginManager, 'save_session')` decorator, its mock
       parameter, and lines 290-291 (the comment and
       `mock_save.assert_not_called()`).
     - Remove the two `with patch.object(self.manager, 'save_session'):`
       wrappers (304, 329) and dedent their bodies.
     - In `TestAuthenticationIntegration` (471-488), remove the
       pickling-stub lines (475-478), `temp_dir`, `session_file` and the
       whole `tearDown`, and construct `LoginManager(self.mock_driver,
       self.mock_wait)`.
     - Then remove `pickle` and `tempfile` if they are unused.
   - **`tests/unit/test_session_persistence.py::test_session_workflow`:**
     keep it; it covers `login_with_session_persistence`.
     - Build `LoginManager(mock_driver, mock_wait)` with no temp file.
     - Drop the `save_session` stub and its comment (40-42), and the
       `save_session` reset and assertion lines (55, 61, 66).
     - Drop the temp-file setup and the `finally` cleanup, and the "no
       saved session" wording in the print at 44.
   - **`tests/conftest.py:371-372`:** drop the `save_session` mock line
     and the `# Session persistence` comment above it.
   - **`tests/unit/test_cli_arguments.py`** (it builds its own copy of the
     parser):
     - remove `--clear-session` from that parser;
     - delete `test_clear_session_argument` and
       `test_clear_session_execution`;
     - delete `test_all_arguments`, which then duplicates
       `test_multiple_arguments`;
     - remove the `clear_session` assertions and the `--clear-session`
       combinations from `test_no_arguments`, `test_debug_argument`,
       `test_force_login_argument`, `test_multiple_arguments`,
       `test_argument_combinations` (8 cases → 4, so the subtest count
       drops) and `test_argument_processing_flow`.
   - **Leave alone:** the `sample_session_data`/`expired_session_data`
     fixtures (`tests/conftest.py`), their demo tests and
     `tests/SHARED_FIXTURES_GUIDE.md`. They are test-only dict fixtures
     and outside this approval. Record them in `docs/known-issues.md`'s
     Leftovers entry as a later deletion candidate.
5. **Docs**
   - **`README.md`:** remove the `--clear-session` usages (105, 218) and
     the troubleshooting bullet (255). In § "Session Persistence", delete
     the "Session Data" paragraph (221) and keep the Chrome-profile text.
   - **`CLAUDE.md:27`:** drop "+ session cache in
     `.cache/session_data.pkl`".
   - **`docs/validation/smoke-test-recipe.md`:** drop `.cache/` from the
     cwd-relative list (20), and "session cache" from the worktree note
     (23).
   - **`docs/plans/2026-12-19-REVIEW_PLAN.md:257`:** drop
     `--clear-session` from the list of kept flags.
   - **`docs/known-issues.md`** § "Leftovers from the Phase 2 deletions":
     - delete the `SESSION_MAX_AGE_SECONDS` and `save_session` bullets;
     - add the session-data fixtures bullet (step 4);
     - cut the fix sketch down to "Narrow the bare excepts in Phase 3;
       delete the session-data fixtures at the next deletion ⏸."
   - **`docs/decisions.md`:** add the entry "2026-12-19: remove the
     write-only session file and `--clear-session`". Say what, why, that
     the user chose to drop the flag, and what happens to the file already
     on disk (Finish). Carry the evidence in the entry itself, because this
     plan and the known-issues bullets are deleted: "no reader: `grep -rn -e
     'pickle.load' -e 'session_file' --include=*.py packages` found only the
     writer (`login_manager.py:409`) and the unlink (`:422`); login persists
     via `chrome_profile/`", plus the PR number.
   - **`.gitignore`:** leave its `.cache` and `session_data.pkl` lines.

## Gate (PASS criteria)

- `grep -rnw -e save_session -e clear_session -e SESSION_MAX_AGE_SECONDS -e session_file packages karaoke_automator.py tests tools --exclude-dir=archive`
  prints nothing.
- `grep -rn -e '--clear-session' -e 'session_data\.pkl' -e 'session cache' packages karaoke_automator.py tests tools README.md CLAUDE.md docs/validation docs/architecture.md docs/known-issues.md docs/plans/2026-12-19-REVIEW_PLAN.md --exclude-dir=archive`
  prints nothing. Word the new fixtures bullet without `session_data.pkl`
  or "session cache".
- The unit and regression suites have zero failures, and the regression
  suite still shows 1 passed. The commit body lists each removed test id
  with its reason.
- `$P/ruff check . --statistics` shows no code above the baseline above.
- `$P/python karaoke_automator.py --help` exits 0 and doesn't list
  `--clear-session`.
- **Code review (gate 2, parent plan § Review gates):** a Fable reviewer;
  fix Critical and Important findings, then one re-review.
- **Live check**, with the user's OK naming the song: one smoke run per
  `docs/validation/smoke-test-recipe.md`. The login code is Selenium glue
  (project CLAUDE.md). PASS means:
  - the recipe's Pass bullets;
  - `automation.log` shows a successful login;
  - no "Session data saved" line;
  - no new `.cache/session_data.pkl` in the primary checkout (compare its
    mtime before and after).

## Finish

- Last commit: delete this plan. Then merge per the global completion
  procedure and fast-forward the primary checkout.
- **The file already on disk:** `/Users/victorbrilon/Code/kv-downloader/.cache/session_data.pkl`
  holds session cookies and is mode 644. Once the code no longer writes
  it, ask the user's OK to delete it and the then-empty `.cache/`. Nothing
  will document it after this PR.
