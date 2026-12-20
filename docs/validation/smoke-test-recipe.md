# Live smoke test: one song, without touching `songs.yaml`

Routed from CLAUDE.md ("Validating a fix end-to-end against the live site").
Use it after dependency bumps, changes to `direct_api/` or the Selenium glue,
and to smoke-test a feature branch from its worktree before merge.

## Why not a CLI flag

- `karaoke_automator.py` has no flag for the songs file; it always reads
  `songs.yaml`, which holds the user's real queue.
- `--max-tracks N` limits tracks **per song**, so with a 6-song queue
  `--max-tracks 1` downloads 6 tracks and leaves 6 one-track song folders.

## Recipe

`KaraokeVersionAutomator` takes `config_file`. Put a one-song YAML and this
runner in the scratchpad.

- **cwd is always the primary checkout** (the repo root, never a worktree):
  `chrome_profile/`, `.cache/` and `logs/` are cwd-relative.
- **`PYTHONPATH`** is the code under test: the primary checkout for `main`,
  or the worktree path for a branch (worktrees have no `.env`, Chrome
  profile or session cache, and the branch must never be checked out in the
  primary).
- **`.env` is not cwd-relative**: `config.py` calls `load_dotenv()` with no
  path, which searches upward from `config.py`'s own folder, so a worktree's
  code finds none. The runner loads the primary's `.env` by path first;
  `load_dotenv` never overrides a variable that is already set.
- **`SMOKE_DOWNLOAD_FOLDER`** (optional, the default for review work): a
  scratch folder that replaces `DOWNLOAD_FOLDER` for this run, so a song the
  user already finished downloads again without touching `~/Dropbox`, and
  the user's finished folder serves as the audio reference. Its parent
  must exist (`chrome_manager` creates only the last level). For
  finalisation changes, where Dropbox sync matters, it may be a throwaway
  folder inside `~/Dropbox` (user OK; never a song folder). Omit it to
  download into the real folder (new songs only).
- **`SMOKE_BROWSER_ONLY=1`** (optional): runs with `direct_api=False`, the
  runner's equivalent of `--legacy-selenium-download`.

```python
import os
import sys
from dotenv import load_dotenv

PRIMARY = os.getcwd()  # always the primary checkout
if os.environ.get("SMOKE_DOWNLOAD_FOLDER"):
    os.environ["DOWNLOAD_FOLDER"] = os.environ["SMOKE_DOWNLOAD_FOLDER"]
load_dotenv(os.path.join(PRIMARY, ".env"))

import karaoke_automator as ka

expected = os.path.realpath(os.environ["PYTHONPATH"].split(os.pathsep)[0])
actual = os.path.dirname(os.path.realpath(ka.__file__))
assert actual == expected, f"testing {actual}, expected {expected}"

ka.setup_logging(False)
a = ka.KaraokeVersionAutomator(
    headless=True, show_progress=True, config_file=sys.argv[1],
    direct_api=not os.environ.get("SMOKE_BROWSER_ONLY"),
)
try:
    a.run_automation()
finally:
    if a.chrome_manager:
        a.chrome_manager.quit()
```

Download the song whole, so no folder is left half-filled. Run it in the
background (a Fastly CAPTCHA pops up a Chrome window for the user to solve).
Afterwards copy `logs/automation.log` to the scratchpad: the next run
overwrites it.

> The branch and scratch-folder modes were written 2026-12-19 from code
> reading and not yet run live. Record the first live run here.

**Pass:**
- the song summary shows N/N;
- at least 60 s after the run ends, the folder holds N `.mp3` files and no
  `.part`/`.crdownload` (reverts came up to 40 s late, see
  `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`);
- in scratch-folder mode, the audio check against the user's finished folder
  passes (`tools/audio_check.py`, once it exists; method and limits in
  `docs/investigations/2026-10-13-basket-503-shifted-audio.md` § "Diagnostic recipe").

Report how many tracks went direct-API (`✅ direct-API:` lines) and how many
through the browser (`Clicking download button`), and the basket.php 503
count (`switching the rest`). A 503 in a one-song run is normal (every song
hit one on 2026-12-19); "direct-API exercised" means at least one
`✅ direct-API:` line.

## Reading a page's mixer script

For site-change questions (e.g. a `CaptureError`), log in through the
automator rather than `tools/probe_script_source.py` (see `tools/README.md`):
`a.login()`, then `a.get_available_tracks(url)`, then read the inline
`script:not([src])` text containing `mixer.` via `a.driver.execute_script`.
Mask long quoted values before printing them (`mixer.parameters.bkac` and
cookies are session data).

## Harmless noise

`Error sending stats to Plausible` comes from Selenium Manager's usage
reporting failing to connect; it doesn't affect the run.
