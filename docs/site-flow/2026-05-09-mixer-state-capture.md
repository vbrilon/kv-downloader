# Mixer State Capture (verified 2026-05-09)

Every parameter that `karaoke-version.com`'s `basket.php` endpoint
expects is reachable from a single inline `<script>` block on a logged-in
song page. **No UI download click is required to capture them.** This is
the foundation of the direct-API download path
(`packages/download_management/direct_api/session_capture.py`).

## TL;DR

Find the inline script containing `mixer.setLevels(...)`. Regex-extract
everything from its source. Done.

## What basket.php expects

Captured live URL on bryan-adams/18-til-i-die.html (probed 2026-05-08):

```
https://www.karaoke-version.com/basket.php?
  prodid=21279320 &
  s=40852 &
  pannings=1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,0.10,0.11,-100.12,0.13,0 &
  pitch=0 &
  precount=1 &
  bkac=editf &
  famid=5 &
  method=ajax &
  trackslevels=1,0.2,0.3,100.4,...,0.13,0
```

## Where each param lives in the DOM

The page's inline mixer-init script (single `<script>` block,
identifiable by `mixer.setLevels(`) contains every literal value as
either a `mixer.setX("...")` call or a direct property assignment inside
`mixer.getMixCallback`:

```js
$(document).ready(function () {
    mixer = new Mixer(document.querySelector('.mixer'));
    mixer.setTracksDescription([...]);                      // not used
    mixer.setPrecount("1");                                 // → precount
    mixer.setPitch("0");                                    // → pitch
    mixer.setLevels("1,0.2,0.3,100.4,...,0.13,0");          // → trackslevels TEMPLATE
    mixer.setPannings("1,0.2,0.3,...,-100.12,0.13,0");      // → pannings
    mixer.setStrings({...});                                // not used

    mixer.getMixCallback = function () {
        mixer.parameters.bkac = "editf";                    // → bkac
        mixer.parameters.s = 40852;                         // → s (song id)
        mixer.parameters.prodid = 21279320;                 // → prodid (product id)
        mixer.uri = '/my/begin_download.html?id=21279320&famid=5';
                                                            //   ↑ famid extracted from here
    };
    mixer.editMixCallback = function () { ... };            // not used
    mixer.init('/i/song/i40852/0/multi.json', 214);
});
```

Two of the params we send aren't in the script:
- `method` — always `"ajax"` (hardcoded in our code; the live JS only
  emits this method, never another).
- `trackslevels` (the per-track form) — *built* per track from the
  template using `direct_api.trackslevels.build_trackslevels()`.

## Live JS state vs static script source

The static script source is the *initial* state of the page —
basically a snapshot baked in at page-load time. The live `window.mixer`
object reflects the *current* state, which can diverge from the static
source in two directions:

**Live is incomplete.** `mixer.parameters` at probe time only carries
`{famid, method, precount}` — `prodid`/`s`/`bkac` are only assigned
inside `getMixCallback`, which runs when the user clicks download. For
these params we MUST scrape the static source.

**Live diverges from static for anything UI-mutable.** This is the
tricky case. Any value that can be changed via a UI interaction
(checkbox click, slider drag, dropdown select) updates `window.mixer`
live but does NOT mutate the inline `<script>` source. If we read the
static value, we capture the page's *initial* state, not what the user
has set up. **For UI-mutable params, we MUST read live state.**

Concrete examples seen in the wild:

| Param | UI control | Static value | Live value |
|---|---|---|---|
| `precount` | "Intro count" checkbox | the page's default (often `"0"`) | `"1"` after `ensure_intro_count_enabled` clicks the checkbox |
| `pitch` | key adjustment widget | `"0"` in the script | reflects user's current key choice; the site can remember it across page loads (below) |
| `pannings` | per-track pan slider | initial pan distribution | post-user-adjustment if anyone moves a slider |

The orchestrator calls `ensure_intro_count_enabled` before
`capture_session`, so the live `precount` is always `"1"` by the time
we capture, but the static script source still says `"0"` for songs
that initialized with the checkbox unchecked. Reading the static value
silently downloaded tracks without a precount click — the
2026-05-09 "no intro click on tracks" bug. Fix:
`session_capture._read_live_precount` reads
`window.mixer.parameters.precount` and overrides the static value.

Since fix 4 (2026-12-20) the orchestrator no longer relies on that
read: a page reload after the click (e.g. `capture_session` navigating
when the URL string differs, finding F19) resets the live value too.
`_download_all_tracks_direct_api` always sends `precount=1`, the way it
sends `pitch`, and logs a warning when the captured value differed. The
browser path reads `parameters.precount` and `mixer.pitch` live before
every download (`TrackManager.read_mixer_state`; `docs/decisions.md`,
"2026-12-20: mixer state after reload").

### Live check, fix 4 (2026-12-20)

Smoke run, *Fortunate Son* at key +2, browser path, scratch folder:

- `window.mixer.pitch` is the key in semitones: it read `2` right after
  `adjust_key` clicked up twice from `0`.
- **The key survived a page reload**: after `driver.refresh()` it still
  read `2`, and that track rendered at +2. So a reload does not reset the
  key; the site remembers it (where — cookie, local storage or account —
  is not known). A song can therefore open at the key of an earlier
  download, which is why key 0 is set explicitly. Whether a reload resets
  the intro count was not observed (it was on throughout).
- The server's filename carries the key (`+2` for every render at +2;
  format: `docs/site-flow/download-filename-format.md`). The parser reads
  it, but `extract_track_label` returns None at a key by design, so the
  direct path has no label check for keyed renders: one more reason keyed
  songs stay on the browser path.
- Run B, the same song at key 0 right after: the page opened at the
  remembered `+2`, and `adjust_key` clicked down twice to `0`. All 7 tracks
  then matched the key-0 reference audio 1.000 (`tools/audio_check.py
  match`). Direct-API capture, run ~1.5 s after the key change, failed
  with unparseable track URLs (`docs/known-issues.md` § "Mixer state
  limits (fix 4)").

**Rule of thumb:** if a value can be changed without reloading the
page, read it live. Add a `_read_live_<param>` helper that prefers the
live JS read and falls back to the static value only when the live
read fails.

`mixer.getPannings()` returns the runtime pannings string. Today our
code uses the static `mixer.setPannings("...")` literal because no
codepath touches pan sliders programmatically. If a future feature
auto-pans (e.g. spread mono drums), switch to the live getter.

### Track URLs at a non-zero key (2026-12-20)

Probe of *Fortunate Son* opened at the remembered key +2, reading
`window.mixer.tracks` (paths only, no query string):

| Track | URL ends in |
|---|---|
| Intro count Click | `/1.mp3` |
| Drum Kit | `/2.mp3` |
| Bass, Rhythm / Arr. / Distorted Electric Guitar, Lead Vocal | `/p2.mp3` (each under its own path) |

- Pitched tracks are served as `p<key>.mp3`; click and drums aren't
  re-pitched and keep `/<src_id>.mp3`. So `_READ_MIXER_TRACKS_JS` can't read
  a source id for pitched tracks, and `capture_session` raises
  `unparseable src_id`. No other field of a track object holds the id
  (fields: `index`, `url`, `description`, `isClick`, `color`, and audio
  objects).
- Right after `adjust_key` clicks from 0 to +2, capture still worked (the
  URLs hadn't changed yet), and basket.php accepted `pitch=2`: the click and
  drum renders came back named `…Custom_Backing_Track+2).mp3`. Click and
  drums have no pitch, so this doesn't show the audio was pitched.
- A run where the page opened at +2 failed capture with 5 unparseable
  entries, exactly the pitched tracks.

Record: `docs/validation/2026-12-20-direct-api-keyed-experiment.md`.
Decision: `docs/decisions.md`, "2026-12-20: keyed songs stay on the browser".

## Probes used to verify

- `tools/archive/probe_dom_scrape.py` — broad scan for hidden inputs, data-attrs,
  window globals, script regex matches, meta tags.
- `tools/archive/probe_dom_deep.py` — drills into inline scripts, dumps every
  line mentioning `mixer.`, `basket`, `trackslevels`, `bkac`, `pannings`.
- `tools/archive/probe_mixer_state.py` — dumps `window.mixer` keys, parameters,
  pannings, getter return values.
- `tools/archive/probe_script_source.py` — dumps the full inline mixer-init
  script verbatim.

Re-run any of them against a different song's page if you suspect the
site changed.

## When this might break

- Inline script gets minified or split across multiple `<script>`
  blocks → the `mixer.setLevels` marker hunt in `session_capture.py`
  might miss it. **Detect:** `parse_mixer_script` raises `CaptureError`.
  **Recover:** automatic fallback to the legacy Selenium download path
  for that song.
- Site adds a CSRF token to `basket.php` → 403 response.
  **Detect:** `BasketUpdateError` with status 403. **Recover:** legacy
  fallback (and update this doc + the regexes).
- `mixer.parameters.{prodid,s,bkac}` move out of `getMixCallback` →
  could be set inline directly. Update the regexes in
  `session_capture.py` accordingly; the fixture
  `tests/fixtures/mixer_init_script.js` is the canonical example to
  diff against.
