# Experiment: direct-API at a changed key, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md), with a scratch runner that
lifted the key gate and accepted server labels whose key suffix equals the
song's key. Code: `main` at `ecef11c`. *Fortunate Son*, key +2, scratch
download folders. Outcome: `docs/decisions.md`, "2026-12-20: keyed songs
stay on the browser".

| Run | What happened |
|---|---|
| 1: all tracks | Page at key 0 before setup, `adjust_key` clicked to +2, capture worked. Click and Drum Kit went direct-API, each render named `…+2).mp3` and label-verified. A basket.php 503 (15.7 s) sent the other 5 to the browser (all at key 2). 7/7, exit 0. |
| 2: 5 pitched tracks only | Page opened at the remembered +2. Capture failed: `mixer.tracks contained 5 entries with unparseable src_id`, exactly the pitched tracks. All went to the browser. |
| Probe | `window.mixer.tracks` at +2: click `/1.mp3`, drums `/2.mp3`, every pitched track `/p2.mp3`; no other field holds a source id (`docs/site-flow/2026-05-09-mixer-state-capture.md` § "Track URLs at a non-zero key"). |

Audio, run 1's folder against the user's key-0 folder (`tools/audio_check.py
match`): PASS, with Drum Kit and Click at 1.000 and the browser's pitched
tracks at 0.927–0.978. A pitch shift lowers the envelope score a little;
unpitched tracks stay at 1.000. That was the planned objective pitch check
(a direct-API pitched track scoring below 1.000 against key 0 and ~1.000
against the browser's +2 render), but no pitched track got through
direct-API, so it was never applied. `dupes`: PASS.

Side effect: the site now remembers *Fortunate Son* at +2.
