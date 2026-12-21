# basket.php 503s: why every song hit one, and staying on direct-API after one

Routed from the CLAUDE.md doc index. Source: Phase 3 concern-1 review
(`2026-12-19-codebase-review-findings.md`), building on
[`2026-10-13-basket-503-shifted-audio.md`](2026-10-13-basket-503-shifted-audio.md).
Nothing here was tested live. No request disguising: out of scope by project rule.

## "Every song" is the ceiling, not the rate

After one 503 the song leaves direct-API, so 5 songs give at most 5
"switching" lines. The 2026-12-19 run had 25 `✅ direct-API` lines and 5
503s (51 attempted − 46 completed): about 5 of 30 basket calls, ~17 %. At
that rate a 9-track song hits one ~80 % of the time. Check: the 503's
position within a song should look geometric (it was 2nd to 11th).

## Hypotheses, each with the observation that decides it

| # | Hypothesis | Confirms / refutes |
|---|---|---|
| H1 | Tail of basket.php latency (mean 4.8 s; Fastly cuts at ~15 s). | Histogram of `basket X.Xs` on `✅` lines; a tail toward 10–14 s confirms. Needs elapsed time on the 503 line (findings F30): ~15 s every time = first-byte timeout; < 1 s = a different 503. |
| H2 | Pacing: the next basket goes 0.2 s after the previous transfer (`BETWEEN_TRACKS_PAUSE`); the browser spaces renders ~25 s. | Browser tracks failing 0/21 vs direct 5/30 points to the path. Then one song with a 5–10 s pause: rate and `basket_s` should drop. |
| H3 | Origin session lock: basket.php queues behind another request on the same session (the Selenium page shares the cookies). | Chrome network log during the direct phase for overlapping requests; bimodal `basket_s`. |
| H4 | Render cost per song or track (duration, track count, key). | Correlate `basket_s` and 503s with MP3 size, track count, `pitch`, soloed track. Same song twice: same track = deterministic. |
| H5 | Origin load by time of day (both bad runs were evening). | Same songs at another hour. |
| H6 | Fastly throttling this client. | 503 body and headers: "first byte timeout" text vs a rate-limit page, `Retry-After`. |

H1 with H2 are the most likely. Logging elapsed time and `body[:200]` on the
503 (findings F30) is the cheapest step and separates most of these in one run.
Done in fix 2 (2026-12-20): the 503 message carries both.

## Browser-path evidence (2026-12-20)

The browser path hits basket.php 503s too; they showed up as "no dialog"
misses, not as failures, so "browser 0/21" under H2 undercounted. The click
recorder (`docs/known-issues.md`, "First browser download click can get no
dialog") logged 32 browser clicks over 3 songs, each spaced by the 90 s or
render-length gaps of the browser path:
- 31 good: basket.php replied in 0.5–13.3 s (median 5.8 s; 7 over 10 s);
- 1 miss: basket.php **503 after 15.5 s** (Fastly's first-byte cutoff).

This supports H1 (the slow tail reaches the cutoff) and weakens H2 (a
browser basket call, sent well after the previous render, still got a
503). One 503 is a small sample; the recorder stays on, so every browser
run adds data. Afterwards the browser path waited 90 s before the next
click and the next tracks' audio was correct.

## Experiment 1: when does a 503'd render finish? (2026-12-20)

Browser path (direct-API was blocked by Fastly), all 6 songs of
`songs.yaml` into scratch folders. A wrapper around the smoke runner (not
committed; scratchpad only): on a "no dialog" click whose basket.php got a
503, send nothing else and poll `begin_download.html` from the page every
~3.7 s until 150 s after the click, logging (time, hash, label) and saving
each new render's MP3 for `tools/audio_check.py`.

One 503 caught (*Just A Girl*, Bass: basket.php 503 at 15.6 s):
- the first poll, **30.1 s** after the click, already returned a new hash
  labelled Bass; it never changed after that;
- that MP3 matched the user's finished Bass at **1.000** (`audio_check.py
  match`): the late render was the right track's audio.

So for this one case condition 2 under "Can a song stay…" held: the render
finished 15–30 s after the click, before the 90 s browser wait ended, with
label and audio agreeing. One case, and the window between 15.6 and 30 s
was not sampled.

**Cost:** after 13 polls (47 s) Fastly served its challenge page instead
of the link; the next two tracks failed (song stopped after 3, as
designed) and the next song asked for a CAPTCHA, which the user solved
(`docs/site-flow/2026-10-13-fastly-bot-challenge.md`, "Known gaps"). The
run was stopped there. A repeat needs sparser polling: e.g. one poll at
~20 s and one at ~45 s after the click, which would also sample the
unsampled window.

## Can a song stay on direct-API after a 503?

With today's code, no: re-sending puts a second render in flight, and the
label can't detect the shift (it follows the cart, not the audio).

A continuation is safe only if all of these hold, each confirmed live:

1. One basket request produces at most one render, and renders complete in
   request order.
2. After a 503 on track K nothing else is sent; the next fresh hash is K's
   late render with the cart still on K, so label and audio agree. Save it
   as K; nothing is then in flight when K+1 is requested.
3. If no fresh hash appears within T, the request was dropped, not pending
   (White Room's second 503 shifted nothing). Without proof, a timeout still
   falls back to the browser.
4. Nothing else put a render in flight: no re-basket, no challenge retry, no
   earlier `MixGenTimeout` (findings F7).

**Experiment:** a scratch-folder smoke with a diagnostic mode: after a 503,
keep polling, log `(time, hash, label)` per poll, save every distinct hash,
then `tools/audio_check.py` against a browser reference set.

**Stronger alternative (needs a spike):** verify content, not the label.
`mixer.tracks[K].url` (read in `session_capture.py`) is the per-track source
audio; matching each download's envelope to its own source would catch every
shift. Unknown: whether those files are fetchable and full-length, and how
the precount offsets them.
