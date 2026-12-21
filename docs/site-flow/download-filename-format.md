# The site's download filename

Routed from the CLAUDE.md doc index. The one home for the format of a
track file's name as karaoke-version.com serves it, and for what the code
reads from it.

## Format

```
<Artist>_<Title>(<Track_Label>_Custom_Backing_Track<key>).mp3
```

- `<Track_Label>`: the soloed track's name with `_` for spaces; punctuation
  may be dropped (`Arr_Electric_Guitar` for the page's "Arr. Electric
  Guitar") and it can be shorter than the page's caption (`Click` for
  "Intro count Click").
- `<key>`: empty at key 0, else the key, e.g. `+2`.
- The same name appears in the CDN URL of a direct-API render
  (`begin_download.html`'s link) and as the file the browser saves.

| Form | Example | Seen |
|---|---|---|
| Plain | `Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3` | live, every run |
| Keyed | `…(Bass_Custom_Backing_Track+2).mp3` | live, fix 4 smoke run A (2026-12-20) |
| Negative key | `…(Bass_Custom_Backing_Track-1).mp3` | live, Phase 4 step 1 smoke run B (2026-12-20), every track at −1 |
| Chrome duplicate | `…(Bass_Custom_Backing_Track) (1).mp3` | Chrome's rule when the name is taken; not seen in this project's logs |
| Title with parentheses | `Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3` | parse case, from the 2026-07-30 investigation |
| No label | `…(Custom_Backing_Track-1).mp3` | old test fixtures only, origin unknown; no track label, so it identifies nothing |

## What reads it

- `parse_download_filename` (`packages/download_management/direct_api/direct_downloader.py`)
  returns `(label, key)`. It walks backward from the label's closing paren,
  so parentheses in the title don't confuse it.
- **Direct path:** `extract_track_label` uses the label only at key 0 (the
  direct path never renders a key; `docs/decisions.md`, fix 4 item 2) and
  checks that a render names the requested track
  (`docs/investigations/2026-07-30-wrong-track-audio.md`).
- **Browser path:** `classify_download` (`download_manager.py`) accepts a
  file only when it is new since the pre-click snapshot, its label names
  the current track among the song's tracks, and its key suffix equals the
  song's key (`docs/decisions.md`, "2026-12-20: browser path file identity
  (Phase 4 step 1)").

**The label proves which track was requested, not what audio the file
holds**: a late render can carry the right name and the previous track's
audio (`docs/investigations/2026-10-13-basket-503-shifted-audio.md`).

If the site changes this format, every browser download fails with
"Unidentified download file" and the direct path drops to hash-only
checks: update this page and `parse_download_filename` together.
