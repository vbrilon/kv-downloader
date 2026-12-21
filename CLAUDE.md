# CLAUDE.md — Project Index

Project: automated downloader for individual instrument tracks from
purchased songs on karaoke-version.com. Selenium-driven login + mixer
setup, direct-HTTP per-track downloads.

## Core facts

- **Default download path**: direct-HTTP API (`packages/download_management/direct_api/`).
  ~12 s/track. Fallback: legacy Selenium flow when capture fails, and
  for the **rest of the run** when Fastly blocks the HTTP calls but not
  the browser (clearance lasts ~1 h), and for the **rest of the song**
  after a basket.php 503 or another request that may still render (late
  renders shift audio by one track; `docs/architecture.md` § fallback chain).
  Songs with a `key` other than 0 always use the browser, into a
  `<name> (+N)` folder.
- **Entry point**: `karaoke_automator.py` (CLI). Songs configured in
  `songs.yaml`.
- **Python venv**: project root contains `pyvenv.cfg`; use `bin/python`
  (Python 3.14, Homebrew `python@3.14`). If `bin/python` is a dangling
  link, Homebrew removed that formula: rebuild the venv (README setup).
  Never use plain `venv .` or `--clear` here: the env dir is the repo
  root, so the first overwrites `.gitignore` and the second wipes the repo.
- **Tests**: `bin/python -m pytest tests/unit/` — 639 tests as of
  2026-12-20.
- **Lint/format**: `bin/ruff check .` and `bin/ruff format --check .`
  (`.pre-commit-config.yaml` also lists black, but pre-commit isn't
  installed in the venv).
- **Auth**: `KV_USERNAME`/`KV_PASSWORD` in the gitignored `.env`, Chrome
  profile in `chrome_profile/`.
  All of these are secrets (global rules): never print, commit or copy them.
- **Downloads land in**: `~/Dropbox/New_Song_Tracks/<song folder>/`
  (resolved by `packages/file_operations/file_manager._download_folder`).
  `~/Dropbox` is a symlink to an external SSD; Chrome (legacy path)
  needs macOS permission to write there.

## Doc index — read these when…

| When you're doing… | Read… |
|---|---|
| User-facing setup (install, songs.yaml format, CLI flags) | `README.md` |
| Anything structural — new package, refactor, component wiring, error-handling change | [`docs/architecture.md`](docs/architecture.md) |
| Current per-track perf budget + reliability data | [`docs/baselines/`](docs/baselines/) — newest file wins |
| Working on a specific in-flight feature, OR brainstorming a new design/feature (check for cancelled approaches first) | [`docs/plans/`](docs/plans/) — newest plan wins; cancelled plans include rationale ("don't retry this") |
| Site DOM behavior, modal open/close, hidden inputs, mixer init script | [`docs/site-flow/`](docs/site-flow/) |
| Updating a CSS/XPath selector | [`docs/site-flow/selectors.md`](docs/site-flow/selectors.md) **and** `packages/configuration/selectors.py` |
| How basket.php params are captured from the page (direct-API foundation) | [`docs/site-flow/2026-05-09-mixer-state-capture.md`](docs/site-flow/2026-05-09-mixer-state-capture.md) |
| Fastly bot-check CAPTCHA ("Client Challenge"), "No tracks found" on every song, direct-API "Fastly bot challenge", runs switching to browser downloads | [`docs/site-flow/2026-10-13-fastly-bot-challenge.md`](docs/site-flow/2026-10-13-fastly-bot-challenge.md) |
| Legacy/browser downloads produce no file (modal shows, then `success=False`), Chrome download-folder permissions | [`docs/investigations/2026-10-13-legacy-download-external-volume.md`](docs/investigations/2026-10-13-legacy-download-external-volume.md) |
| A run reports success but a track has no `.mp3`; leftover `.part`/`.crdownload` files in a song folder | [`docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md`](docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md) |
| Parsing or matching a downloaded file's name, the server's track label, a key suffix in a filename | [`docs/site-flow/download-filename-format.md`](docs/site-flow/download-filename-format.md) |
| Building or parsing a `trackslevels` query value | [`docs/site-flow/trackslevels-format.md`](docs/site-flow/trackslevels-format.md) |
| Why same-input MP3 renders produce different SHA-256s (don't write equality tests) | [`docs/site-flow/mp3-encoder-nondeterminism.md`](docs/site-flow/mp3-encoder-nondeterminism.md) |
| Looking for known-but-deferred work / open issues | [`docs/known-issues.md`](docs/known-issues.md) |
| Why something was decided (review ground rules, accepted trade-offs); recording a new decision | [`docs/decisions.md`](docs/decisions.md) |
| About to delete or archive code, a tool or a CLI flag; is X still used? | [`docs/investigations/2026-12-19-dead-code-inventory.md`](docs/investigations/2026-12-19-dead-code-inventory.md) — evidence table (review plan Phase 2) |
| Fixing a correctness bug in a download path; is X already a known finding? (Phase 3 review, severities, fix order, Phase 4 feed) | [`docs/investigations/2026-12-19-codebase-review-findings.md`](docs/investigations/2026-12-19-codebase-review-findings.md) |
| Phase 4 step 3 deletions: what was proposed, the evidence, what the user approved | [`docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md`](docs/investigations/2026-12-20-phase4-step3-deletion-candidates.md) |
| basket.php 503 rate, or whether a song can stay on direct-API after a 503 | [`docs/investigations/2026-12-19-basket-503-hypotheses.md`](docs/investigations/2026-12-19-basket-503-hypotheses.md) |
| Investigating a past bug — has someone already chased this? | [`docs/investigations/`](docs/investigations/) |
| A track's audio is a *different* track, comparing MP3 audio (sample-level vs loudness-envelope correlation), parsing the server's track label from the CDN filename | [`docs/investigations/2026-07-30-wrong-track-audio.md`](docs/investigations/2026-07-30-wrong-track-audio.md) |
| Where the last session left off | `HANDOFF.md` when present (archive: `docs/handoff-*.md`) |
| A track contains the wrong instrument (e.g. "Bass has the drums"), basket.php 503s, label-verified but wrong audio | [`docs/investigations/2026-10-13-basket-503-shifted-audio.md`](docs/investigations/2026-10-13-basket-503-shifted-audio.md) — evidence, mechanism, audio diagnostic recipe |
| About to touch direct-API code (download_management/direct_api/) or debug a download issue | [`docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`](docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md) — postmortem + diagnostic playbook + known gaps |
| Research spike before designing a feature | [`docs/spikes/`](docs/spikes/) |
| Validating a fix end-to-end against the live site (one-song smoke runner, page-script probe) | [`docs/validation/smoke-test-recipe.md`](docs/validation/smoke-test-recipe.md), past runs in [`docs/validation/`](docs/validation/) |

## Working agreements (project-specific)

- **Git**: the global worktree + PR self-merge flow.
- **TDD** for direct-API and trackslevels code (pure functions / HTTP
  with mocked `requests.Session`). Smoke against the live site after
  any change touching `direct_api/` or Selenium glue.
- **Check `docs/plans/` before brainstorming a new design or feature.**
  Plans that landed are pruned; plans that remain are either active
  or **cancelled with a postmortem explaining why** (e.g. tier2
  parallel downloads — single-account parallelism is structurally
  infeasible). Reading the cancellation rationale first prevents
  re-investigating a dead end.
