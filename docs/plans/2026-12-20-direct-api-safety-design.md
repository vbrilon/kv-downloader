# Design: Phase 3 fix 2, direct-API safety (2026-12-20)

Routed from `docs/plans/2026-12-19-REVIEW_PLAN.md` § Phase 3 and the findings
doc `docs/investigations/2026-12-19-codebase-review-findings.md` § "Proposed
fix order" item 2. Approved by the user 2026-12-20. Deleted when the fix
merges (plan § Phase 3). Implementation plan:
[`2026-12-20-direct-api-safety.md`](2026-12-20-direct-api-safety.md).

## Intent

A direct-API track is reported downloaded only when a real MP3 of the
requested track is on disk; nothing the downloader does destroys an earlier
finished file; a network error fails one track, never the whole song or run.

## Scope

F5, F6, F11, F18, F30, F2's `requests`-wrapping half, F12's size/header
check (fix order item 7), and the seven deferred minors of fix 1
(`docs/handoff-2026-12-20-0119.md` § "Deferred minors"; the user chose to
fold them in).

**Non-goals:** F7 (waits on an experiment); quarantining `.crdownload`
leftovers and the other fix-3 file-safety items; a changed `key` (fix 4).

## Approaches considered (by finding)

- **F11 `.part` handling:** (a) rename an existing `X.mp3.part` to
  `X.mp3.part.leftover` before fetching; (b) fetch to a different temp name
  and never touch `.part`. Picked (a): the leftover is logged and named
  plainly, and fix 3 will reuse the `.leftover` convention for
  `.crdownload`. (b) silently leaves a file that looks like a live temp.
- **F18 verified flag:** a field on `DownloadResult` (picked) vs comparing
  the downloader's tallies before and after. A field says it per track.
- **F12 junk `.mp3`:** overwrite it vs set it aside first. The browser
  path refuses to rename onto an existing file (`file_manager.py:447-450`),
  so the junk file is set aside (`X.mp3.leftover`) before any download.

## Decisions

1. **F5.** After a 200, reject the MP3 when: the body is empty; its size
   differs from `Content-Length` (when present and no `Content-Encoding`);
   `Content-Type` contains `text/html`; or its first bytes are not an MP3
   header (`ID3`, or a frame sync `0xFF` + top three bits of the next byte
   set). A Fastly challenge body raises `BotChallengeError` (run stops, as
   for other challenges); any other rejection raises `MP3FetchError`
   (retried by `_fetch_mp3_with_retry`).
2. **F6.** `_last_hash`/`_last_filename` advance as soon as polling accepts
   a render, before the fetch.
3. **F11.** As above, with a numeric suffix if `.leftover` exists; logged
   with name and size.
4. **F2/F30.** `basket.php`: a `requests.ConnectTimeout` (never reached the
   server) raises `BasketUpdateError` (that track fails); every other
   `requests.RequestException` raises `BasketTimeoutError` (the request may
   have reached the server, so the rest of the song goes to the browser,
   as for a 503). **Executor's call, refining the approved design** (which
   said "read timeout → 503, anything else fails the track"): a connection
   reset after the request was sent is just as ambiguous as a read
   timeout, and `requests` can't tell the two apart, so the safe side wins.
   `begin_download.html`: a `RequestException` or a non-200 status raises
   a new `DirectAPIRequestError` (track fails). The 503 message gains
   elapsed seconds and a 200-char body excerpt.
5. **F18.** `DownloadResult.verified: bool`; the log line says
   `verified '<label>'` only when true, else
   `UNVERIFIED (hash-only; server label '<label>')`.
6. **F12.** A track file counts as present only when it is ≥ 256 KiB and
   starts with an MP3 header. Measured: all 633 library tracks are ≥ 3 MB
   and 400 of 400 sampled start with `ID3`. Before a download, an unusable
   `X.mp3` is set aside as `X.mp3.leftover` and logged.
7. **Minors 1–7** as the dated handoff lists them; minor 1 logs the
   printed summary at INFO (file only) instead of ERROR when it was
   printed; minor 3 names "before the first song" in the abort reason.
