# Smoke runs: Phase 4 step 1 (browser file identity), 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`feature/phase4-legacy-hardening`, browser only (`SMOKE_BROWSER_ONLY=1`),
scratch download folder, *Fortunate Son* (7 tracks).

| Run | Key | Result | Audio check vs `~/Dropbox/New_Song_Tracks/Fortunate Son` |
|---|---|---|---|
| A | 0 | 7/7, exit 0, 3 m 20 s | `match` PASS, 7/7 at 1.000 |
| B | −1 | 7/7, exit 0, 2 m 39 s, folder `Fortunate Son (-1)` | `dupes` PASS; `match` PASS, each track's best match is itself: drums and click 1.000, pitched tracks 0.937–0.990 |

- Every file was accepted by the new gate; no "not renamed", "Unidentified",
  "key suffix" or stray-file warning, and no "Closing a download dialog
  left open" line (gate 2's pass condition: the dialog closed normally on
  every track).
- Run B gave the first live negative-key filenames:
  `…(Bass_Custom_Backing_Track-1).mp3` (`../site-flow/download-filename-format.md`).
- Run A: the first track's click got no dialog in 30 s and no file in 60 s;
  the Tier 1 retry downloaded it correctly, and no late file appeared
  (`../known-issues.md`, "First browser download click can get no dialog").
