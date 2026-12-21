# Smoke runs: click recorder, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/click-probe`, browser only (`SMOKE_BROWSER_ONLY=1`), key 0, scratch
download folders, run one after another. What the records mean:
`docs/known-issues.md`, "First browser download click can get no dialog".

| Song | Recorder version | Result | Misses | Audio (`match`, `dupes`) | Folder ≥ 60 s after |
|---|---|---|---|---|---|
| *Tush* (10) | first (`403ed9c`) | 10/10, 109.0 s | 0 | PASS 10/10, PASS | 10 `.mp3`, clean |
| *Plush* (10) | first (`403ed9c`) | 10/10, 276.1 s, 1 retry | 1 | PASS 10/10, PASS | 10 `.mp3`, clean |
| *One Way Or Another* (11) | review fixes (`480ad36`: request ids, stale replies) | 11/11, 178.9 s | 0 | PASS 11/11, PASS | 11 `.mp3`, clean |

Each run loaded the worktree's code at its start; the review fixes landed
while *Plush* was running.

**Good clicks (31):** every record shows, within 2–5 ms of the install,
`click A (untrusted)`, `getMix`, `editMix`, `XHR GET /basket.php`; basket.php
replied 200 after 0.5–13.3 s (median 5.8 s), then `begin_download.html` was
fetched (~0.2–1.2 s) and the dialog opened. So the recorder sees the render
request. A Google Analytics `fetch` appears on some records.

**The miss (*Plush*, Arr. Electric Guitar, 9th click):**
`click A +4 ms, getMix +4 ms, editMix +4 ms, XHR GET /basket.php +5 ms,
/basket.php → 503 +15483 ms`. No dialog; "No download file" at 90 s; the
Tier 1 retry succeeded and the song's audio check passed.

No Fastly CAPTCHA appeared in these runs.

Also checked before the runs, in a throwaway headless Chrome against a local
fake page (not the site): every event recorded exactly once over two clicks,
the page's own XHR/fetch handlers still got their replies, no query string
in the summary, recorder properties non-enumerable, a reply after the next
install marked `stale reply`, an aborted request shown as `→ abort`.
