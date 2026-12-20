# Archived tools

Kept as evidence for the docs that cite them; not maintained, not linted, and their import paths assume the old location.

Index: [`tools/README.md`](../README.md). Archived 2026-12-19 per
`docs/decisions.md` 2026-12-19 "Phase 2 dead-code inventory outcome"
(evidence: `docs/investigations/2026-12-19-dead-code-inventory.md` § 2).

## Tier-2 parallel-download probes

All cited by the postmortem in `docs/plans/2026-05-08-tier2-parallel-downloads.md`,
which explains why single-account parallelism is infeasible.

- `probe_concurrent_tabs.py` - multi-tab downloads in one Chrome (Approach A).
- `probe_concurrent_processes.py` - multiple Chrome processes (Approach B).
- `probe_direct_fetch.py` - multi-tab plus direct URL fetch via `requests`.
- `probe_network_capture.py` - full HTTP/CDP capture during one download.
- `probe_direct_api.py` - direct `basket.php`/`begin_download.html` calls and the
  race test; also cited by `docs/site-flow/trackslevels-format.md` (edge slots
  must not change).
- `diag_solo_only.py` - production-path solo verifier.
- `diag_basket_http.py` - header/cookie diagnostic for `basket.php` replay.

## Mixer-state capture research

Cited by `docs/site-flow/2026-05-09-mixer-state-capture.md` § "Probes used to verify".

- `probe_dom_scrape.py` - broad scan for hidden inputs, data-attrs, window globals.
- `probe_dom_deep.py` - inline-script lines mentioning `mixer.`, `basket`, `trackslevels`.
- `probe_mixer_state.py` - `window.mixer` keys, parameters, pannings, getters.
- `probe_script_source.py` - dumps the full inline mixer-init script. Also cited by
  `docs/validation/smoke-test-recipe.md` § "Reading a page's mixer script".

  On 2026-12-19 it failed its own login ("verification unsuccessful" ~20 ms after
  submit; cause not investigated) while the automator's login worked. Use the
  automator-based probe in the smoke recipe instead.

## Selector and solo checks

- `inspect_selectors.py` - checked whether the `.track` selectors are UA-gated, which
  led to the two-markup-variant finding; cited by the comment in
  `packages/configuration/selectors.py`.
- `verify_solo_button_detection.py` - live check of the solo-active detection fix
  (2026-05-08); not cited by any doc.
