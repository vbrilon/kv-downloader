# Development Tools

Standalone scripts, separate from the test suite.

- `audio_check.py` - checks downloaded tracks hold the right audio (`match` against a
  reference folder, `dupes` within one folder). Usage: `docs/validation/smoke-test-recipe.md`
  § "Audio check".
- `csv_to_songs.py` - converts a CSV of songs into `songs.yaml` entries via site search.
  Usage: `README.md`.
- `probe_track_mapping.py` - reports which server track each `trackslevels` position
  returns. Usage: `docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`.

Retired probes and inspection scripts, kept as evidence for the docs that cite them:
[`archive/README.md`](archive/README.md).
