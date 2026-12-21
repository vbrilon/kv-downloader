# Smoke run: Phase 6 small fixes, 2026-12-20

Routed from CLAUDE.md ("Validating a fix end-to-end"). Recipe:
[`smoke-test-recipe.md`](smoke-test-recipe.md). Branch
`fix/phase6-small-fixes` at `5ac8193` (PR #49), browser only
(`SMOKE_BROWSER_ONLY=1`), key 0, scratch download folder, *Fortunate Son*
(7 tracks). The change: the inline-popup closer's 3 bare `except:` became
`except Exception:`, the partial scan reads each file separately, and the
readiness warning prints whole seconds.

| Check | Result |
|---|---|
| Tracks | 7/7, exit 0, 5 min 57 s; 3 tries failed (see below), all recovered by retries |
| Renames | all 7 `📝 Cleaned filename` correct |
| Folder ≥ 60 s after the run | 7 `.mp3`, no `.part`/`.crdownload`/`.leftover` |
| Audio | `tools/audio_check.py match` vs `~/Dropbox/New_Song_Tracks/Fortunate Son`: PASS, 7/7 at 1.000; `dupes`: PASS |
| Popup closer | ran after each opened dialog (`✅ Closed inline popup using: button[class*='close']`) |
| Readiness warning | `within 30s` (was `within 29.899…s`) |

Missed dialogs: 3 in 10 clicks (Bass, Lead Vocal, Bass again in the Tier 1
retry), each a basket.php **503 after ~15.7 s** in its `🔎 Click record`,
the cause in `docs/known-issues.md`, "First browser download click can get
no dialog". Lead Vocal succeeded in the Tier 1 retry, Bass in the final
retry. No miss without a basket.php request.
