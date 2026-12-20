# Decision log

Material decisions: what, why, date. Never rewrite an entry; supersede it
with a new one that names the old. Routed from the CLAUDE.md doc index.

## 2026-12-19: codebase review ground rules

Context: `docs/plans/2026-12-19-REVIEW_PLAN.md`. Approved by the user.

1. **Self-merge after gates; smoke before merge for behaviour changes.** A
   review PR merges once its gates pass. One that changes runtime behaviour
   of the direct-API, Selenium, download, retry or finalisation code merges
   only after a live smoke run passes; if the user declines the run, the PR
   stays open. Why: unit tests mock the site, and the false-success bugs in
   this repo only showed live.
2. **No repo-wide `ruff format`.** 112 files would change, burying every later
   review diff. Format only what a change touches anyway, if at all.
3. **"Archive" means `tools/archive/`** with a README line per file saying why
   it was kept, so docs that cite an archived tool still resolve.
4. **Ask before inventorying the CLI modes.** The profile, baseline and A/B
   modes' current use is only known to the user, so the dead-code inventory
   starts by asking.
5. **Smoke runs default to a scratch download folder.** Re-downloading a
   finished song into a scratch folder avoids moving the user's Dropbox
   folders and gives a reference for an audio check. Finalisation changes, where Dropbox sync matters, use a new song in the
   real folder or, with the user's OK, a throwaway folder inside `~/Dropbox`. Why: moving a folder out
   of a synced Dropbox folder deletes it in the cloud, and the recipe's
   file-count check can't tell wrong audio from right.
