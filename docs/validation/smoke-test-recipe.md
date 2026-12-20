# Live smoke test: one song, without touching `songs.yaml`

Routed from CLAUDE.md ("Validating a fix end-to-end against the live site").
Use it after dependency bumps or changes to `direct_api/` or the Selenium glue.

## Why not a CLI flag

- `karaoke_automator.py` has no flag for the songs file; it always reads
  `songs.yaml`, which holds the user's real queue.
- `--max-tracks N` limits tracks **per song**, so with a 6-song queue
  `--max-tracks 1` downloads 6 tracks and leaves 6 one-track song folders.

## Recipe

`KaraokeVersionAutomator` takes `config_file`. Put a one-song YAML and this
runner in the scratchpad, and run them from the repo root (cwd matters for
`.env`, `chrome_profile/` and `logs/`) with `PYTHONPATH=<repo root>`:

```python
import sys
import karaoke_automator as ka

ka.setup_logging(False)
a = ka.KaraokeVersionAutomator(headless=True, show_progress=True, config_file=sys.argv[1])
try:
    a.run_automation()
finally:
    if a.chrome_manager:
        a.chrome_manager.quit()
```

Pick a song from the user's queue and download it whole: the full run then
skips its finished tracks, and no folder is left half-filled. Run it in the
background (a Fastly CAPTCHA pops up a Chrome window for the user to solve).

**Pass:** the song summary shows N/N and the folder holds N `.mp3` files with
no `.part`/`.crdownload` (see
`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`).
~12 s/track means direct-API ran; much slower means it fell back to the browser.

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
