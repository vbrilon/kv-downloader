# Browser-path baseline and Phase 5 measurement (2026-12-20)

Phase 5 of the 2026-12-19 review plan (deleted; `docs/decisions.md`, "2026-12-20: codebase review complete") (efficiency, measured waste
only). Supersedes nothing: the direct-API numbers in
[`2026-05-09-direct-api-baseline.md`](2026-05-09-direct-api-baseline.md)
and the plan appendix's 2026-12-19 batch are still the latest for that path
(Fastly blocked direct-API live runs on 2026-12-20).

## Sources

- 2026-12-19 real batch (plan appendix): 5 songs, 46 tracks, 763 s of song
  time (16.6 s/track); 21 tracks via the browser after one basket.php 503
  per song; direct-API mean 14.6 s/track (basket 4.8, render 4.7,
  transfer 5.1).
- "Before": `feature/remove-di` smoke, *Fortunate Son*, browser only,
  7/7 in 203.7 s (`docs/validation/2026-12-20-remove-di-smoke.md`).
- "After": `feature/faster-folder-poll` smoke, same song and mode, 7/7 in
  185.7 s, audio PASS.

Both runs were timed from log timestamps; the method is the plan appendix's.

## Where a browser track's time goes

| Step | Before (median, range) | After | Avoidable? |
|---|---|---|---|
| Solo, verify, click | ~0.5 s | same | no |
| Click → modal says ready (server render) | 7.6 s (5.6–34.4) | 13.0 s (5.1–18.6) | no: the site |
| Ready → file found | **2.1 s** (2.1–6.1) | **1.6 s** (1.1–2.9) | the poll lag: fixed |
| File found "written N s ago" | 1 s on 5 of 7 | 0 s on 7 of 7 | |
| Gap between tracks | 0.3 s | same | no |
| Missed dialog (no modal) | 1 per run, 90 s + a retry | same | blocked, below |
| Per song: Chrome start, login check, page | ~5 s | same | no |

Render time varies run to run; the per-run totals mostly track it and the
missed dialog, not the change.

## Change made (Phase 5)

The browser monitor polled the song folder every 1 s, then every 2 s once a
partial download existed. Now 0.5 s throughout (`DOWNLOAD_CHECK_INTERVAL`).
Measured saving ~0.5 s per browser track (median 2.1 → 1.6 s); about 10 s
on a 21-browser-track batch. Rollback: revert the PR or raise the constant.
Decision: `docs/decisions.md`, "Phase 5: browser folder poll".

## Costs looked at and left alone

- **Missed dialog**, ~90 s per miss, about 1 in 10 browser tries in the
  2026-12-20 smoke runs: the biggest avoidable cost, but cutting the wait is
  unsafe until a missed click is shown to start no render
  (`docs/decisions.md`, "browser path time limits", item 4;
  `docs/known-issues.md`, "First browser download click can get no dialog").
- **Direct-API render poll** (`poll_interval` 2 s): faster polling saves
  ~0.5 s/track but doubles requests to the site while Fastly challenges
  this path, and can't be smoke-tested now.
- **Fixed sleeps** (`BETWEEN_TRACKS_PAUSE` 0.2 s, solo polling in
  `track_manager.py`): under 1 s per track together.
- **End-of-run download wait**: already bounded to live partials (fix 3).
- **basket.php 503 → rest of song via the browser**: a correctness
  safeguard, owned by fix 5 (F7), not Phase 5.
