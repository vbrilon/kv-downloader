# HANDOFF

Last session: 2026-12-20. It finished the review plan's Phase 4: browser
path file identity, time limits and dead-code deletions, merged as PRs
#38–#40. Detail and evidence: [`docs/handoff-2026-12-20-2129.md`](docs/handoff-2026-12-20-2129.md).

## Next session: start here

Read first, in order:
1. [`docs/plans/2026-12-19-REVIEW_PLAN.md`](docs/plans/2026-12-19-REVIEW_PLAN.md):
   the STATUS line, Ground rules (deletions need the user's OK at a ⏸;
   list each candidate's helpers too), Review gates.
2. [`docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md`](docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md)
   § D, and [`docs/investigations/2026-12-19-dead-code-inventory.md`](docs/investigations/2026-12-19-dead-code-inventory.md) § 4
   (what `packages/di/` is and why it goes).
3. [`docs/architecture.md`](docs/architecture.md): how `DownloadManager` is
   built and the error-handling notes.
4. [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md),
   before any live run.

Rules to keep in mind:
- Enter a worktree on a `feature/*` branch **before the first edit**, docs
  included. Worktrees have no venv: run
  `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  and `.../bin/ruff` from inside the worktree; redirect test output to a
  file.
- Unit tests that reach track-file code must patch `DOWNLOAD_FOLDER` (both
  `packages.configuration.config.DOWNLOAD_FOLDER` and the package re-export
  `packages.configuration.DOWNLOAD_FOLDER`); under pytest it resolves to the
  user's real library (`docs/architecture.md` § "Testing & regressions").
- Never run `venv .` without `--without-scm-ignore-files`, and never use
  `--clear` (CLAUDE.md § Core facts).
- Live runs follow the smoke recipe only. The user's standing OK
  (2026-12-20): any song in `songs.yaml`, scratch-folder mode.
- Don't propose disguising requests to get past Fastly's bot check. Waiting
  doesn't unblock the fast path either
  (`docs/site-flow/2026-10-13-fastly-bot-challenge.md`, "Clearance").
- `sudo` can't go through the `!` prefix. Command lines for the user carry
  no `#`.

Next actions:
1. **Remove `packages/di/` (426 lines).** The user approved this as its own
   PR (`docs/decisions.md`, "2026-12-20: Phase 4 step 3 deletions"); no new
   ⏸ is needed for the DI package itself, but anything else that turns out
   unused needs one.
   - Only production consumer: `karaoke_automator.py:19` (import) and
     `:118-127`, which build `DownloadManager` through the container.
     Replace with a direct `DownloadManager(driver, wait,
     progress_tracker=…, file_manager=self.file_manager,
     chrome_manager=self.chrome_manager, stats_reporter=self.stats)`.
   - `download_manager.py:37` imports the interfaces for type hints only.
   - What `DownloadManager` calls on its collaborators:
     `chrome_manager.set_download_path`, `file_manager._is_audio_file`,
     `.clean_downloaded_filename`, `.setup_song_folder`,
     `.validate_audio_content`, `progress_tracker.update_track_status`
     (10×), `stats_reporter.record_track_completion` (8×).
   - **Traps to check before deleting:** the factory substitutes
     `NullProgressTracker` when `self.progress` is None (`show_progress`
     False), and not every `progress_tracker` call is guarded
     (`_setup_download_context`): guard the calls or keep a tiny null
     object. `ChromeManagerAdapter` bridges `quit_driver` to `quit()`:
     check nothing relies on it. After a CAPTCHA solve `_swap_browser`
     hands a new driver to the managers: check it still reaches
     `DownloadManager`.
   - Tests: delete `tests/unit/test_dependency_injection.py`; 5 files wrap
     `FileManager` in `FileManagerAdapter` (`test_browser_file_identity`,
     `test_browser_time_limits`, `test_stuck_processing_regression`,
     `test_download_detection_regression`, `test_song_folders`): pass the
     real `FileManager` instead.
   - Also drop `watchdog` from `requirements.txt` (no importer since PR
     #40; confirm with grep).
   - Update `docs/architecture.md` (DI mentions), inventory § 4 and the
     candidates doc § D with the outcome, and the CLAUDE.md test count.
   - Then: full suite, ruff, a fresh review (wiring change), one
     browser-only smoke run (*Fortunate Son*, scratch folder, standing OK),
     audio check, PR, self-merge, update the plan's STATUS line.
2. Then **Phase 5** of the review plan (measured waste only; ⏸ before any
   change).
3. Small fixes for Phase 6: one try/except wraps the whole partial scan in
   `_check_for_in_progress_downloads`; the readiness warning prints a float.
4. **Standing follow-up the user asked for:** when a Fastly CAPTCHA next
   appears and the user solves it, run a scratch-folder direct-API smoke
   at once (clearance lasts ~1 h). The user tells you when.
5. Ask whether there are new songs to download; if yes, run the
   rename-revert confirm-cause procedure first
   (`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`
   § "How to confirm the cause").

## Repo state

- `main` at the 2026-12-20 handoff commits, after PR #40; the primary
  checkout may lag (don't run git there).
- Last verification (PR #40): **PASS** unit tests 674 passed / 11
  deselected; **PASS** ruff (no new findings); **PASS** smoke, *Fortunate
  Son* browser-only 7/7, audio 7/7.
- **NOT TESTED live:** late-file wait, stall, stop-after-3 (unit-tested);
  direct-API (Fastly).

## Blocked / waiting

- Direct-API live check: needs a CAPTCHA solve first (follow-up 4). That
  run also calibrates `tools/audio_check.py`'s `LOW` floor.
- The missed-dialog cause (known-issues, "First browser download click can
  get no dialog"): page ready, click doesn't register; a fix needs a
  missed-vs-good click comparison first.
- The rename-revert cause waits on the user downloading new songs while
  running the `fs_usage` capture.
- Fix 5 (F7) waits on its experiment
  (`docs/investigations/2026-12-19-basket-503-hypotheses.md`).
