# Development Tools

Standalone scripts, separate from the test suite. Run them from the repo
root. A tool that imports `packages/` without putting the root on
`sys.path` itself (`csv_to_songs.py`) must run as a module,
`bin/python -m tools.<name>`: `bin/python tools/<name>.py` puts `tools/` first
on `sys.path` and fails with `No module named 'packages'`.

- `audio_check.py` - checks downloaded tracks hold the right audio (`match` against a
  reference folder, `dupes` within one folder). Usage: `docs/validation/smoke-test-recipe.md`
  § "Audio check".
- `csv_to_songs.py` - converts a CSV of songs into `songs.yaml` entries via site search.
  Usage: `README.md`.
- `probe_track_mapping.py` - reports which server track each `trackslevels` position
  returns. Usage: `docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`.

Retired probes and inspection scripts, kept as evidence for the docs that cite them:
[`archive/README.md`](archive/README.md).
