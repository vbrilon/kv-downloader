# Architecture

A code-structure reference for the karaoke-version.com automation. Read
this before making structural changes (new modules, cross-cutting
refactors, dependency-injection rewiring, error-handling overhauls).

For user-facing setup (install, songs.yaml format, CLI flags), see the
top-level `README.md`. For the current per-track performance budget and
reliability data, see `docs/baselines/` (newest file wins). For verified
DOM selectors and download-modal behavior, see `docs/site-flow/`.

---

## Package layout

```
packages/
├── authentication/        # Login, session persistence, chrome_profile reuse
├── browser/               # Chrome setup, download-path management
├── configuration/         # YAML parsing, validation, constants, site selectors
├── csv_converter/         # CSV → songs.yaml search (used only by tools/csv_to_songs.py)
├── download_management/
│   ├── download_manager.py   # Legacy Selenium per-track flow (fallback)
│   └── direct_api/           # Default direct-HTTP flow (post 2026-05-08)
├── file_operations/       # File cleanup, path rewriting, audio validation
├── progress/              # Live progress bar + stats reporter
├── track_management/      # Track discovery, solo isolation, mixer controls
└── utils/                 # Logging, error handling, bot check, click helpers, solo state, track files
```

---

## Configuration (`packages/configuration/`)

- **`config.py`**: centralized constants — WebDriver timeouts
  (`WEBDRIVER_DEFAULT_TIMEOUT`, …), sleep intervals
  (`PROGRESS_UPDATE_INTERVAL`, …), retry limits, polling intervals and the
  browser path's time limits (`BROWSER_FILE_START_LIMIT`, …), file-match ratios, UI constants.
  Consumers bind values at import (`from ...config import X`). To
  override a value at run time or in a test, patch it in the consuming
  module, e.g. `packages.download_management.download_manager.BROWSER_FILE_START_LIMIT`.
  Setting `config.X` afterwards changes nothing; that is why the deleted
  A/B baseline tester never varied anything (see
  `docs/investigations/2026-12-19-dead-code-inventory.md` § 1). A
  "rollback via config constant" therefore means editing `config.py`.
- **`config_manager.py`**: `songs.yaml` parsing + validation.
- **`selectors.py`**: site CSS/XPath selectors (see
  `docs/site-flow/selectors.md`). Not the only home: about 30 literal
  selectors remain in `track_manager.py` and `download_manager.py`, so grep
  the code too when the site changes.

---

## Wiring

`KaraokeVersionAutomator` (`karaoke_automator.py`) builds every component
from the concrete classes. The browser path's `DownloadManager` gets the
automator's `FileManager`, `ChromeManager`, `StatsReporter` and
`ProgressTracker`; the last is `None` when the progress display is off, so
`DownloadManager` guards each progress call. After a CAPTCHA solve,
`_swap_browser` hands the new driver to each component that holds one.
(`packages/di/`, a container with interfaces and adapters, was removed on
2026-12-20; `docs/decisions.md`, "Phase 4 step 3 deletions".)

---

## Error handling (`packages/utils/error_handling.py`)

Decorators for Selenium and validation calls. Only `login_manager.py` uses
them in production code; `ErrorContext` is used only by its tests:
- **`@selenium_safe`** — Selenium operations
- **`@validation_safe`** — bool-returning validation methods
- **`ErrorContext`** — context manager for compound operations

---

## Track management (`packages/track_management/`)

Up to 15 tracks per song (data-index 0..14). Track types are detected
automatically (`click`, `bass`, `drums`, `vocal`, `standard`) and feed
adaptive timeouts:

| Track type | Solo activation timeout |
|------------|-------------------------|
| Standard, ≤8-track song | 8s |
| Standard, 9+-track song | 10s |
| Bass / drums | 10s |

(`_wait_for_solo_activation` uses `max(8, type timeout)`, so the 7 s
`SOLO_ACTIVATION_DELAY_SIMPLE` never applies on its own.)

**Solo isolation** (`solo_track`) is two-phase:
1. **Phase 1**: poll button class/ARIA/data-state every 200 ms (300 ms
   for click tracks), up to the timeout in the table above.
2. **Phase 2**: deterministic DOM signal that the audio server has
   synced (typically 0.3-2 s; capped at ~5.3 s: 0.3 s, then 25 polls at
   200 ms).

`ensure_only_track_active()` clears just the conflicting solos
(selective) instead of all solos (full clear) to avoid race conditions
in headless mode.

---

## Download management (`packages/download_management/`)

### Default: direct-API (`direct_api/`)

Per-track downloads are three HTTP calls — no UI click, no Chrome
download manager. ~2× faster per track than the legacy path.

| Module | Role |
|---|---|
| `trackslevels.py` | Pure functions for the `trackslevels` query param. Bare-numeric edges (precount flag) preserved verbatim — changing them returns HTTP 500. |
| `direct_downloader.py` | `DirectDownloader.download_track()`. Calls `basket.php` with new trackslevels, polls `begin_download.html` until a render is both fresh (the CDN URL hash flips) and labelled as the requested track by the server's filename (hash-only, counted in `label_unverified`, when the label can't be resolved), fetches MP3. Maintains `_last_hash` so subsequent calls skip the re-snapshot. 3× retry with exponential backoff on transient CDN failures. Rejects a fetched body that isn't a whole MP3 (HTML, empty, short of `Content-Length`, under the track floor, no MP3 header); sets an existing `.part` aside as `.part.leftover` first. |
| `session_capture.py` | `capture_session(driver, song_url)` reads cookies, UA, and the basket template from the page's inline `mixer.setLevels` script. Pure parser is unit-tested; Selenium glue is verified by smoke runs. |

### Reliability: the fallback chain

A direct-API failure on one track does not abort the song, and it is
**not** retried via legacy Selenium (per-track legacy retries turned one
bad session into many minutes of waiting; the user re-runs instead):

```
direct-API attempt
   │ MixGenTimeout / BasketUpdateError / MP3FetchError / wrong-track render
   ▼
its reason is noted for the summary; next track continues
   │ 2 consecutive failures
   ▼
cascade abort: the song's remaining tracks are skipped

direct-API attempt
   │ BasketTimeoutError / DirectAPIRequestError (a render may be in flight)
   ▼
this track and the rest of the song go through the browser
```

What sends the rest of a song to the browser (a request the server may
still render late, shifting later tracks by one): a basket.php 503; a
basket.php `requests` error other than one that provably never left
(connect timeout, refused, DNS: those fail only the track as
`BasketUpdateError`); and `DirectAPIRequestError`, i.e. begin_download.html
unreachable or non-200 on the baseline snapshot, or on any poll when no
render was accepted by the deadline (polling goes on after a failed poll;
it may have hidden the render). Why:
`docs/decisions.md`, "2026-12-20: direct-API safety".

The Tier 1 (same song) and Tier 2 (end of run) legacy retries in
`karaoke_automator` take legacy-path failures, plus any track counted as
downloaded whose final `<track>.mp3` is missing from the song folder
(`_queue_missing_track_files`, added 2026-12-19). A retry entry leaves the
queue only when its retry succeeds, or when the browser path stops its song
after 3 failed tracks in a row (`_download_tracks_browser`; then the song
is retried nowhere this run).

### End of run: the summary is the song folder

The failure summary does not trust what the download code recorded. At the
end of the run `_flag_missing_track_files` checks every expected track
(every track of every song that reached track processing, within
`--max-tracks`) for a usable `<sanitized name>.mp3`, and `_display_failure_summary`
lists each missing one with the last reason noted for it, plus the songs
that failed as a whole (no tracks found, re-login failed, an error in the
song). The success line prints only when both lists are empty, the check
itself ran, and the run wasn't cut short. Stats keep one entry per track,
and tracks found missing are counted failed there too.

**Usable track file** (`packages/utils/track_files.py`): at least
`MIN_TRACK_BYTES` and starting with an MP3 header. The same test decides the
re-run skip. Before any download, a `<name>.mp3` that was read and isn't
usable is set aside as `<name>.mp3.leftover` (then `.leftover.1`, …) so the
new download can take the name; the direct-API fetch does the same to an
existing `<name>.mp3.part`, and song start does it to every `.crdownload`
in the song folder (`FileManager.cleanup_partial_downloads`). Nothing is
overwritten, and a file that can't be read is never moved (the song fails
instead). At the end of the run, after the missing-track check,
`_clean_up_leftovers` deletes every `.leftover` (`find_leftovers`) in each
song folder of the run whose every track, not only the `--max-tracks` ones,
has a usable `.mp3`; elsewhere, or with `--keep-leftovers`, they are kept.
The summary lists both (`🗑️ DELETED`, `📦 LEFTOVERS KEPT` with the reason);
neither makes a run unclean. Why and the measured floor: `docs/decisions.md`,
"2026-12-20: direct-API safety" and "2026-12-21: delete leftovers once the
song is complete".

One song's unexpected error is recorded and the run moves on. Two errors
stop the run: Chrome gone (`CHROME_GONE`) and an unsolved Fastly CAPTCHA
(`BotChallengeError`); the songs not reached are listed "not attempted".
Ctrl-C/SIGTERM prints the summary of what was reached. Exit codes: 0 clean,
1 anything missing or failed, 130 interrupted (`exit_code_for`). Why:
`docs/decisions.md`, "honest end-of-run reporting"; limits:
`docs/known-issues.md`, "Honest-reporting limits".

**Trap: the progress display wipes later output.** `ProgressTracker.start_song`
starts a thread that runs `clear` and redraws the track table every 0.5 s
until `finish_song()` or `stop_display()`. A song that raises never reaches
`finish_song()`, so anything printed after it (the summary, the stats
report) is erased unless the thread is stopped first: `_finish_run` and
the `_process_songs` error handlers call `_stop_progress_display()`.
Anything new that prints after a song can fail must do the same. Unit tests
built with `tests/automator_helpers.make_automator()` set `progress = None`
and can't see this; use a real `ProgressTracker(show_display=False)`.

`capture_session` runs once per song, before any track. A `CaptureError`
(script structure changed, marker missing) sends the whole song to the
browser, since without `template_params` direct-API can't run at all. Any
other exception from it reaches the per-song error handler and fails the
song.

### Fallback: legacy Selenium (`download_manager.py`)

Active when `--legacy-selenium-download` is passed, when
`capture_session` raises `CaptureError`, for every song with a `key` other than 0 (at a key
capture can't read pitched tracks' source ids; `docs/decisions.md`, "keyed
songs stay on the browser"), for the rest of a
song after a basket.php 503 or another request that may still render
(§ "Reliability: the fallback chain"), and for the rest of the run when
Fastly blocks the HTTP calls (see CLAUDE.md § Core facts).

Before every browser download `_ensure_mixer_state` reads the page's
intro count and key live (`TrackManager.read_mixer_state`): a reload or
the site's memory of an earlier key can leave either wrong
(`docs/site-flow/2026-05-09-mixer-state-capture.md` § "Live check, fix 4").
On a mismatch it reloads and sets them again, and fails the track if they
are still wrong. Why: `docs/decisions.md`,
"2026-12-20: mixer state after reload".

`download_current_mix()` sets up the try (`_setup_download_context`,
`_setup_file_management`, `_get_initial_file_snapshot`), then:
- `_navigate_and_find_download_button()` — page navigation + button location
- `_validate_pre_download_requirements()` — pre-click validation with retry
- `_execute_download_action()` — click + progress update. The click itself
  (`_execute_download_click`) first closes a download dialog left open by
  the previous track, and installs the click recorder (`🔎 Click record`
  log lines; `docs/known-issues.md`, "First browser download click can get
  no dialog").
- `_monitor_download_completion()` — starts a thread that polls the song
  folder every `DOWNLOAD_CHECK_INTERVAL` (0.5 s), accepts only files new
  since the click, and stops at the try's deadline.

Each browser try has one deadline counted from the click, and a song
stops after 3 failed browser tracks in a row: `docs/decisions.md`,
"2026-12-20: browser path time limits (Phase 4 step 2)".

---

## File operations (`packages/file_operations/`)

- **Browser-path file identity** (`download_manager.classify_download`):
  the folder is snapshotted before each download click, and only a file
  that is new since then, whose site filename names the current track at
  the song's key, is renamed to the track. Another track's file is left in
  place with a warning; a file with no usable label fails the track.
  Format: `docs/site-flow/download-filename-format.md`; why:
  `docs/decisions.md`, "2026-12-20: browser path file identity".
- **Cleanup**: renames the accepted file from the site's raw name to
  `<track>.mp3`; direct-API writes already-clean filenames.
- **Success check**: the renamed file must pass `is_usable_track`
  (≥ 256 KiB, MP3 header), else the track fails.
  `validate_audio_content` only logs warnings.

---

## Authentication & session (`packages/authentication/`)

- **Chrome profile reuse** via `chrome_profile/` — persistent login.
- Subsequent runs skip the full login path and resume in 2-3 s
  (vs 4-14 s cold).

---

## Logging (`packages/utils/`)

| Sink | Purpose |
|---|---|
| `logs/automation.log` | Operational tracking; emoji-prefixed for fast visual scan. Written only without `--debug`. |
| `logs/debug.log` | Verbose debug; written instead of `automation.log` when `--debug` is passed. |
| `logs/automation_stats.json` | Structured per-track outcomes + success rates. |
| `logs/automation_stats_failed.json` | The same, written instead when the run failed. |

Known noise: `Could not find target button` warnings during multi-step
selector trials are harmless; they're DEBUG-worthy but emitted at WARN.
Filtering them out in tooling is fine.

---

## Testing & regressions

- **Unit tests** (`tests/unit/`): command and current count in `CLAUDE.md`
  § Core facts.
- **`tests/run_tests.py` is live except `--unit-only`.** It runs the
  regression and integration files directly (`python <file>`), which
  bypasses the `live` marker: `--regression-only` logs in, discovers
  tracks, sets up the mixer and solos on the real site in Chrome. It is a
  core-function check, not a timing guard. Live runs follow
  `docs/validation/smoke-test-recipe.md`.
- **Unit tests must patch `DOWNLOAD_FOLDER`** (`monkeypatch.setattr(
  packages.configuration.config, "DOWNLOAD_FOLDER", str(tmp_path))`) before
  reaching any track-file code: under pytest, even from a worktree, it
  resolves to the user's real library (`docs/validation/smoke-test-recipe.md`,
  the `.env` bullet), and the download paths can rename files there.
- **Smoke tests**: real-site runs are the only way to verify capture +
  full-flow behavior; do them after touching `direct_api/` or any
  Selenium glue.

Critical-path tests to keep green: download detection (visible +
headless), completion monitoring, trackslevels parser, direct downloader
retry behavior, session capture script-parser.
`DownloadManager` wiring is checked only by the live-marked
`tests/unit/test_attribute_structure.py` (deselected by default) and by
smoke runs.
