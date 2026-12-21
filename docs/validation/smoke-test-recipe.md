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

Live smoke runs need no per-run OK from the user (`docs/decisions.md`,
"2026-12-20: standing OK for live smoke tests").

`KaraokeVersionAutomator` takes `config_file`. Put a one-song YAML and this
runner in the scratchpad. The YAML needs the top-level `songs:` key, as in
`songs.yaml`; a bare list fails with `'list' object has no attribute 'get'`
before login:

```yaml
songs:
  - url: "https://www.karaoke-version.com/custombackingtrack/<artist>/<song>.html"
    name: "<Song>"
    key: 0
```

- **cwd is always the primary checkout** (the repo root, never a worktree):
  `chrome_profile/` and `logs/` are cwd-relative.
- **`PYTHONPATH`** is the code under test: the worktree path for a branch
  (worktrees have no `.env` or Chrome profile, and the branch must never be
  checked out in the primary). For `main`, use a fresh worktree too: the
  primary checkout often lags `origin/main`, and agents may not run git there
  to update it.
- **Which `.env` loads depends on how Python was started**: `config.py`
  calls `load_dotenv()` with no path. Run as a script, it searches upward
  from `config.py`'s folder, so a worktree's code finds none. Under
  `python -c` and pytest it walks up from the cwd, and a cwd inside
  `.claude/worktrees/` reaches the primary's `.env` (checked 2026-12-20:
  `DOWNLOAD_FOLDER` was the real library). The runner loads the primary's
  `.env` by path first; `load_dotenv` never overrides a variable that is
  already set.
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
ok = None
try:
    ok = a.run_automation()
finally:
    if a.chrome_manager:
        a.chrome_manager.quit()
sys.exit(ka.exit_code_for(ok, False))
```

Download the song whole, so no folder is left half-filled. Run it in the
background (a Fastly CAPTCHA pops up a Chrome window for the user to solve).
Afterwards copy `logs/automation.log` to the scratchpad: the next run
overwrites it. Copy it even when the run fails or is interrupted: a copy
chained after the runner (`…; cp logs/automation.log …`) did not happen
after a Ctrl-C on 2026-12-20, the next run overwrote the log, and only the
console's warnings survived. Copy it by hand before starting another run.

Each run imports the code under test when it starts. In a series of
background runs, editing the worktree mid-series gives later runs
different code: record which commit each run used.

Page JavaScript (e.g. `CLICK_RECORDER_JS`) can be checked before a live run
in a throwaway headless Chrome (`--user-data-dir` a temp folder, never
`chrome_profile/`) against a local fake page served by
`http.server`, which mimics the site's calls: done for the click recorder
(`docs/validation/2026-12-20-click-probe-smoke.md`, last paragraph).

> First live run of the branch and scratch-folder modes: 2026-12-19 (Phase 2
> deletions branch, *Fortunate Son*, 7 tracks, twice). Both worked as
> written: cwd = primary checkout, `PYTHONPATH` = worktree. Both times
> Fastly challenged direct-API right after capture, so all tracks went
> through the browser. Expect that when several runs come close together.

**Pass:**
- the song summary shows N/N, the run prints `✅ All tracks downloaded
  successfully!`, and the runner exits 0;
- at least 60 s after the run ends, the folder holds N `.mp3` files and no
  `.part`/`.crdownload`/`.leftover` (reverts came up to 40 s late, see
  `docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`);
- in scratch-folder mode, the audio check against the user's finished folder
  passes (§ "Audio check" below).

Report how many tracks went direct-API (`✅ direct-API:` lines) and how many
through the browser (`Clicking download button`), and the basket.php 503
count (`switching the rest`; since fix 2 this also counts basket.php request
errors and `DirectAPIRequestError`, so read the line's reason). A 503 in a one-song run is normal (every song
hit one on 2026-12-19); "direct-API exercised" means at least one
`✅ direct-API:` line.

## Audio check

`tools/audio_check.py` (pure Python, needs `ffmpeg` on PATH; method and
limits in its docstring):

```
bin/python tools/audio_check.py match <scratch song folder> ~/Dropbox/New_Song_Tracks/<song>
bin/python tools/audio_check.py dupes <song folder>
```

- `match` PASSes only when every row is `OK` or `AMBIGUOUS`. Failing rows:
  - `WRONG`: a differently named reference matches better;
  - `LOW`: own score below 0.5 (provisional floor);
  - `SILENT`: the track or its reference is silent;
  - `LENGTH`: lengths differ by more than 1 s (truncated download);
  - `NO_REFERENCE`: the track has no reference of its name;
  - `MISSING`: a reference track has no counterpart in the new folder.

  `AMBIGUOUS` rows (another name within 0.01 of its own score, e.g. left/right
  parts of one riff) don't fail the run: check them by ear. Two files whose
  names normalise the same, or the same folder given twice, are usage errors
  (exit 2).
- `dupes` needs at least 2 files (exit 2 otherwise), and FAILs on any pair
  whose loudness envelopes correlate above 0.95:
  `IDENTICAL` means the same render was saved twice, and `SIMILAR` means two
  renders with the same shape, such as a shifted track or near-identical parts.
- Controls run 2026-12-19 on a finished song (Tush, 10 tracks):
  - an identical copy PASSed with every own score at 1.000;
  - `Bass.mp3` replaced by the drum audio: `match` WRONG (own 0.401), and
    `dupes` flagged an IDENTICAL pair;
  - a single reference holding the real bass against drum audio named
    `Bass.mp3`: LOW 0.401;
  - silent `Bass.mp3`: SILENT;
  - `Drum Kit.mp3` cut to 1.5 MB: LENGTH;
  - `Lead Vocal.mp3` removed: MISSING;
  - the closest pair of distinct tracks was rhythm guitar left/right at 0.890.
- Fresh renders, first measurement (2026-12-19, *Fortunate Son*, 7 tracks,
  two browser-path re-downloads against the earlier download): every own
  score was 1.000, so these renders showed no timing offset. Direct-API
  re-download measured 2026-12-20 (*Fortunate Son*, 7/7 direct,
  `docs/validation/2026-12-20-direct-api-smoke.md`): every own score
  1.000 too, as was a late render saved after a basket.php 503. The `LOW`
  floor (`MIN_OWN_SCORE`) stays at 0.5: no offset seen on either path. A
  timing offset between renders lowers the score (a 30 ms shift took a
  drum track to ~0.65 in review); if a fresh render shows one, add a small
  lag search.
- **`match` can't confirm a key.** Against a key-0 reference, tracks
  rendered at +2 still PASS: pitched tracks score 0.93–0.98, and click and
  drums (never re-pitched) 1.000 (2026-12-20,
  `docs/validation/2026-12-20-direct-api-keyed-experiment.md`). A score just
  under 1.000 hints at a pitch change; confirm a key by ear or against a
  reference at the same key. A keyed run also changes the key the site
  remembers for that song (`docs/known-issues.md`, "Mixer state limits").

## Reading a page's mixer script

For site-change questions (e.g. a `CaptureError`), log in through the
automator rather than `tools/archive/probe_script_source.py` (see `tools/archive/README.md`):
`a.login()`, then `a.get_available_tracks(url)`, then read the inline
`script:not([src])` text containing `mixer.` via `a.driver.execute_script`.
Mask long quoted values before printing them (`mixer.parameters.bkac` and
cookies are session data).

## Harmless noise

`Error sending stats to Plausible` comes from Selenium Manager's usage
reporting failing to connect; it doesn't affect the run.
