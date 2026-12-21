# Phase 4 step 1: the browser path saves the right file, or fails — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a browser (legacy Selenium) download is saved under a track's name
only when the site's own filename says it is that track and the file is a
usable MP3; anything else fails the track instead of being reported as a
success.

**Architecture:** the site names every browser download
`<Artist>_<Title>(<Track_Label>_Custom_Backing_Track).mp3`. The direct path
already parses that label (`direct_downloader.extract_track_label`) and maps
it to a track (`identify_track`). This plan factors those two into
filename/name-list helpers, and the browser path's completion monitor
(`download_manager.py`) uses them as an acceptance gate. Smaller fixes
(stale dialog, key result, solo-check selectors) ride along.

**Tech Stack:** Python 3.14, Selenium, pytest with mocked drivers.

**Spec:** the user's choices, 2026-12-20 (to be recorded in Task 5):
Phase 4 option 2 (`docs/decisions.md`, "2026-12-20: the legacy Selenium
path's role (Phase 4)"); a new file without a site label **fails the
track**; a file whose label names a **different** track is **left in
place with a warning**. Findings: F8, F14, F15, F16, F20, F26, F29 in
`docs/investigations/2026-12-19-codebase-review-findings.md`.

## Context for a fresh reader

- Process terms: **gate 1** (adversarial review of this plan) and **gate 2**
  (code review of the built branch) are defined in
  `docs/plans/2026-12-19-REVIEW_PLAN.md` § "Review gates". The **ledger** is
  the executing-plans progress file
  (`.superpowers/sdd/<plan basename>/progress.md`); a **Ruling** is a
  ledger line recording a deviation from this plan and why.
- Earlier fixes this plan builds on: **fix 2** (direct-API safety) added
  `is_usable_track`; **fix 4** (mixer state) added `_ensure_mixer_state`,
  which reads the page's key and intro count before every browser
  download and fails the track if they're wrong. Its smoke runs A (key +2)
  and B (key 0) are the source of the filenames quoted below.
- `_execute_download_action(button, track_index)` (`download_manager.py:335`)
  wraps `_execute_download_click(button)` (`:172`) and updates progress.
- Progress API: `self.progress_tracker.update_track_status(track_index, 'failed')`
  when `self.progress_tracker and track_index`, as the existing failure
  paths in `download_manager.py` do. Stats API:
  `self.stats_reporter.record_track_completion(song_name, track_name, success=False, error_message=…)`.

- Browser download flow, per track (`download_manager.download_current_mix`,
  `packages/download_management/download_manager.py:219`): navigate if
  needed → solo check (`_verify_track_selection_with_retry`) → click the
  download button (`_execute_download_click`, waits ≤30 s for
  `.modal__overlay.is-open`) → `file_manager.wait_for_download_to_start` →
  a completion-monitor thread (`_completion_monitor_worker`) that is joined
  at once. The monitor waits for the dialog's readiness text, closes the
  dialog (`_check_and_handle_inline_popups`), then polls the song folder
  every 1–2 s for up to `DOWNLOAD_MAX_WAIT` (300 s).
- **F8 today** (`_find_new_completed_files`, `download_manager.py:754-804`):
  it accepts any audio file < 300 s old that is either new since the
  snapshot or still has a raw `Custom_Backing_Track` name, and
  `clean_downloaded_filename` renames it to the current track. Identity is
  never checked. The snapshot is taken in the monitor thread, **after** the
  click (`_initialize_monitoring_context`, `:467`), so a fast download is
  already in it; that is why fix 4's run B logged 3 of 7 tracks as
  "EXISTING unprocessed".
- Real browser filenames (fix 4 smoke run B, 2026-12-20):
  `Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3`,
  `…(Click_Custom_Backing_Track).mp3` for the track the page calls
  "Intro count Click", `…(Arr_Electric_Guitar_Custom_Backing_Track).mp3`
  for "Arr. Electric Guitar". At a key: `…(Bass_Custom_Backing_Track+2).mp3`
  (smoke run A, `docs/site-flow/2026-05-09-mixer-state-capture.md`
  § "Live check, fix 4").
- `extract_track_label(url)` (`direct_downloader.py:139`) only accepts a
  stem ending `_custom_backing_track)`, so it returns None for the keyed
  name. `identify_track(label, mixer_tracks)` (`:183`) does exact match,
  then containment, each only when exactly one track matches; None means
  "unknown".
- Track names on the browser side come from `discover_tracks`
  (`track_manager.py:149`): dicts `{'name', 'index', 'element'}`, `name`
  whitespace-collapsed caption text. The automator registers each song's
  list in `self._song_tracks` (`karaoke_automator.py:871-875`) before any
  download, and both browser call sites of `download_current_mix`
  (`karaoke_automator.py:769`, `:967`) know `song` and `track`.
- Usable-MP3 check: `packages/utils/track_files.is_usable_track(path)`
  (regular file ≥ `MIN_TRACK_BYTES` = 256 KiB, MP3 header), added by fix 2.

## Global Constraints

- Shell/subagent safety rules from the global CLAUDE.md apply to every step.
- Tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  from the worktree; lint: `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>`
  must add no finding over `main`.
- Unit tests that reach track-file code patch `DOWNLOAD_FOLDER` in both
  places (`docs/architecture.md` § "Testing & regressions"), or use
  `tmp_path` song folders passed in directly.
- No deletions in this step (Phase 4 step 3 owns them, with the user's OK).
  `_does_file_match_track` and `track_match` stay, even though unused.
- Log lines name the track and the file; no secrets, no URLs with query strings.

## Review Focus

1. **Chrome's duplicate-name suffix.** When a raw file with the same name
   already exists (e.g. a stray left by the wrong-label rule), Chrome saves
   the next one as `…(Bass_Custom_Backing_Track) (1).mp3`. The label parser
   must still find `Bass` (Task 1 test).
2. **Keyed names** `…Track+2)` and `…Track-3)` parse to the label (Task 1
   test). Which sign the site writes for a key below 0 is not observed;
   accept `[+-]\d+`.
3. **Ambiguous names** (two tracks whose names fold to the same text):
   the label maps to no single track, so the file is treated like an
   unlabelled one and the track fails, with a log line saying the label
   was ambiguous (Task 2 test). Not seen on any song so far.
4. **A late file from an earlier track** lands while the next track is
   monitored: it is left under its raw name with one WARNING per file, and
   the current track keeps waiting (Task 2 test). A later retry of the
   earlier track accepts it, since its label matches and it is < 300 s old.
5. **Each failure is recorded once** in stats: a gate failure inside the
   monitor must not also hit `_handle_timeout` (Task 2 and 3 tests assert one
   `record_track_completion` call and no `_handle_timeout`).
6. **A stray never poisons later tracks**: a file left in place by one
   track is in the next track's snapshot, and only a `match` there counts
   (Task 2 test `test_stray_in_snapshot_does_not_fail_later_track`).

Added beyond the user's two choices, for the reviewers to weigh: the
filename's key suffix must equal the song's key (`unidentified` otherwise).
Fix 4 already checks the page's key before the click; this checks what the
server actually rendered.

---

### Task 1: label helpers for filenames and name lists

**Files:**
- Modify: `packages/download_management/direct_api/direct_downloader.py:129-213`
- Test: `tests/unit/test_track_labels.py` (new)

**Interfaces:**
- Produces, module-level in `direct_downloader.py`:
  - `parse_download_filename(fname: Optional[str]) -> Optional[tuple[str, int]]`:
    `(label, key)` or None when the name has no site label. `label` has
    `_` turned into spaces, stripped, case kept (as `extract_track_label`
    does today); `key` is the `[+-]\d+` suffix as an int, 0 when absent.
  - `identify_track_name(label: Optional[str], names: Sequence[str]) -> Optional[int]`
    (a position in `names`). Folding is the existing `normalize_label`
    (accents stripped, lowercased, non-alphanumerics removed); exact match on
    folded text first, then "folded label is a substring of the folded
    name", each accepted only when exactly one name matches.
- `extract_track_label(url)` becomes: `parsed = parse_download_filename(extract_filename(url))`;
  return the label **only when the key is 0**, else None. So the direct path
  behaves exactly as today (keyed names were None before and stay None;
  keyed songs never use the direct path, fix 4).
  `identify_track(label, mixer_tracks)` maps the result of
  `identify_track_name(label, [t.description for t in mixer_tracks])` back
  to `mixer_tracks[pos].index`. Every existing test stays green unchanged.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_track_labels.py`:
  - `test_plain_label`: `"Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3"` → `("Drum Kit", 0)`.
  - `test_keyed_label_plus` / `test_keyed_label_minus`: `…(Bass_Custom_Backing_Track+2).mp3` → `("Bass", 2)`; `…(Bass_Custom_Backing_Track-3).mp3` → `("Bass", -3)`.
  - `test_chrome_duplicate_suffix`: `…(Bass_Custom_Backing_Track) (1).mp3` → `("Bass", 0)`; `…(Bass_Custom_Backing_Track+2) (12).mp3` → `("Bass", 2)`.
  - `test_title_with_parentheses`: `Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3` → `("Bass", 0)`.
  - `test_no_label`: `"Bass.mp3"`, `"song.mp3"`, `None`, `"x(Bass_Custom_Backing_Track).wav"` → `None`.
  - `test_direct_path_keyed_url_still_none`: `extract_track_label("https://c/sl/k/abc/x(Bass_Custom_Backing_Track+2).mp3")` → `None`.
  - `test_identify_click_by_containment`: `identify_track_name("Click", ["Intro count Click", "Bass"])` → `0`.
  - `test_identify_punctuation`: `identify_track_name("Arr Electric Guitar", ["Arr. Electric Guitar", "Bass"])` → `0`.
  - `test_identify_exact_beats_containment`: `("Lead Vocal", ["Lead Vocal (ad lib)", "Lead Vocal"])` → `1`.
  - `test_identify_ambiguous`: `("Bass", ["Bass", "Bass"])` → `None`; `("Guitar", ["Electric Guitar", "Acoustic Guitar"])` → `None`.
  - `test_identify_unknown`: `("Kazoo", ["Bass"])` → `None`; `(None, ["Bass"])` → `None`.
- [ ] **Step 2: Run them; expect ImportError / FAIL** (`-k track_labels`).
- [ ] **Step 3: Implement** `parse_download_filename`. Parse the stem (name without `.mp3`, case-insensitive):
  first strip one trailing Chrome suffix ` \(\d+\)`, then require it to end with
  `_custom_backing_track` followed by an optional `[+-]\d+` and `)`, then keep
  the existing backward paren-depth walk to find the opening `(`. Lift
  `identify_track`'s exact-then-containment body into `identify_track_name`.
- [ ] **Step 4: Run the new tests and the existing direct-API tests**
  (`tests/unit/ -q -k "track_labels or direct or label"`); expect PASS.
- [ ] **Step 5: Commit** `feat: label helpers for browser filenames (keyed, Chrome duplicates)`.

### Task 2: browser path accepts only a file labelled as the current track (F8)

**Files:**
- Modify: `packages/download_management/download_manager.py` (`download_current_mix`,
  `_monitor_download_completion`, `start_completion_monitoring`,
  `_completion_monitor_worker`, `_initialize_monitoring_context`,
  `_monitor_download_progress`, `_find_new_completed_files`)
- Modify: `karaoke_automator.py:769`, `:967` (pass the song's track names)
- Test: `tests/unit/test_browser_file_identity.py` (new)

**Interfaces:**
- Consumes: Task 1's `parse_download_filename`, `identify_track_name`.
- Produces: `download_current_mix(..., song_track_names=None)`.
  `key_adjustment` (already passed by both callers, unused today) becomes
  the expected key.
- Automator helper `_song_track_names(song) -> list[str]`: `self._song_tracks`
  holds `(song_dict, tracks)` pairs, `tracks` being `discover_tracks`'
  dicts. Return `[t['name'] for t in tracks]` of the pair whose song `is`
  this song, else the first pair with the same `song['url']`, else `[]`.
  Both browser call sites (`karaoke_automator.py:769` in
  `_download_single_track`, `:967` in `_attempt_track_download`) pass
  `song_track_names=self._song_track_names(song)`. `make_automator` is the
  automator test factory in `tests/automator_helpers.py`.

**The gate.** Inputs: the file's name, `track_name`, `names` =
`song_track_names` (if `track_name` is not in it, or it is None/empty, use
`names + [track_name]` / `[track_name]`), the expected key. The target is
`names.index(track_name)` (first occurrence). Classification, computed by
one pure function `classify_download(fname, track_name, names, key) ->
("match" | "other" | "unidentified", detail)` in `download_manager.py`:

| Filename | Class |
|---|---|
| label (Task 1) maps by `identify_track_name` to the target, and the key suffix equals the expected key (no suffix or `+0` = key 0) | `match` |
| label maps to a different position | `other` |
| no label; label maps to no track or ambiguously (`identify_track_name` → None); label matches but the key suffix differs | `unidentified` |

Which files the scan considers (unchanged conditions: audio extension per
`file_manager._is_audio_file` — `.mp3 .aif .wav .m4a`; `age` < 300 s, age
being now − mtime; no sibling `<name>.crdownload`; "raw" means the name
contains `custom_backing_track`, any case):

- **New since the snapshot** (any name): classify it.
  - `match` → candidate.
  - `other` → not accepted; one WARNING per file name per track:
    `⚠️ <file> is '<other>', not '<current>': leaving it in place`.
  - `unidentified` → **fails the track** (see below), unless a `match`
    candidate exists in the same scan; then it gets one ERROR line and is
    left in place.
- **In the snapshot and raw** (a file that landed before this track's
  click, e.g. a late render of an earlier attempt): classify it; only
  `match` makes it a candidate. `other` and `unidentified` are ignored
  silently (DEBUG), so a stray left by an earlier track never fails a
  later one.
- Several candidates in one scan (e.g. a file and its Chrome ` (1)`
  duplicate): accept the one with the newest mtime; the others are left
  in place with one WARNING each.

Unidentified failure: ERROR `❌ <file> has no usable site track name
(<detail>): not saving it as '<current>'`; file left in place; progress
'failed'; exactly one stats failure `"Unidentified download file"`;
`_handle_timeout` not called; `result['success']` False.

- The snapshot moves before the click: `download_current_mix` takes
  `initial_files = self._get_initial_file_snapshot(song_path)` right before
  `_execute_download_action` and passes it through
  `_monitor_download_completion` → `start_completion_monitoring` →
  `_completion_monitor_worker` → `_initialize_monitoring_context` (new
  `initial_files` parameter on each; the last stops taking its own).
- A file already renamed by an earlier track (e.g. `Bass.mp3`) has no raw
  name and is in the snapshot, so it is never considered (unchanged).
- The per-track WARNING dedupe is a `set` of file names stored in the
  monitoring context dict (`context['warned']`).

- [ ] **Step 1: Write the failing tests** (mocked driver, `tmp_path` song
  folder, real files ≥ 256 KiB with an `ID3` header; monitor called directly
  via `_monitor_download_progress` with `_wait_for_download_readiness` and
  `_wait_for_check_interval` patched to return at once):
  - `test_accepts_file_labelled_as_current_track`: raw `…(Drum_Kit_Custom_Backing_Track).mp3` for track "Drum Kit" → `Drum Kit.mp3` exists, `result['success']` True.
  - `test_click_label_matches_intro_count_click`: `(Click_Custom_Backing_Track)` with names `["Intro count Click", "Bass"]`, track "Intro count Click" → accepted.
  - `test_other_track_file_left_in_place`: a raw Bass file while monitoring "Drum Kit" (names include both) → Bass raw file untouched, no `Drum Kit.mp3`, one WARNING naming both; then a Drum Kit raw file appears on a later scan → accepted.
  - `test_unlabelled_file_fails_track`: a new `mystery.mp3` → `result['success']` False, file untouched, exactly one `record_track_completion(..., success=False, error_message="Unidentified download file")`, `_handle_timeout` not called.
  - `test_ambiguous_label_fails_track`: names `["Bass", "Bass"]`, file `(Bass_Custom_Backing_Track)` → fails as above.
  - `test_unknown_label_fails_track`: new `(Kazoo_Custom_Backing_Track)` with names `["Bass", "Drum Kit"]` → fails as above.
  - `test_wrong_key_suffix_fails_track`: key 0, new `(Drum_Kit_Custom_Backing_Track+2)` → fails as above; key 2 with the same file → accepted.
  - `test_stray_in_snapshot_does_not_fail_later_track`: `mystery.mp3` and a raw Bass file (both < 300 s old) are in the snapshot; monitoring "Drum Kit" → no failure, no WARNING; a new Drum Kit raw file is then accepted.
  - `test_existing_raw_match_accepted`: a raw Drum Kit file in the snapshot (landed before the click) → accepted on the first scan.
  - `test_match_wins_over_unidentified_in_same_scan`: a new Drum Kit raw file and a new `mystery.mp3` in one scan → accepted; one ERROR about `mystery.mp3`; no failure.
  - `test_duplicate_candidates_newest_wins`: new `…(Drum_Kit_Custom_Backing_Track).mp3` and `… (1).mp3` (newer mtime) → the ` (1)` file becomes `Drum Kit.mp3`; the other stays, one WARNING.
  - `test_classify_download_table`: the pure function against each row of the table.
  - `test_snapshot_taken_before_click`: patch `_execute_download_action` to create a raw labelled file; the snapshot passed to the monitor does not contain it (assert via the context or by the log line "Found NEW").
  - `test_automator_passes_song_track_names`: `make_automator` with a registered song of tracks `["Bass", "Drum Kit"]`; `_download_single_track` calls `download_current_mix` with `song_track_names=["Bass", "Drum Kit"]`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** per the table. The gate lives in
  `_find_new_completed_files`, which returns accepted files and reports an
  unidentified one (e.g. returns `(accepted, unidentified_file_or_None)`);
  `_monitor_download_progress` fails the track on an unidentified file
  (progress 'failed', one stats failure) and returns without
  `_handle_timeout`. Track WARNINGs already logged in a set on the context.
- [ ] **Step 4: Run the new tests and the full suite**; expect PASS. Update any
  existing test that relied on accepting unlabelled files (list each in the
  ledger as a Ruling with why the new behaviour is the spec's).
- [ ] **Step 5: Commit** `fix: browser path saves a file only when its site label names the track (F8)`.

### Task 3: a bad or unrenamed file fails the track (F15, F29)

**Files:**
- Modify: `packages/download_management/download_manager.py`
  (`_handle_completed_download`, `_validate_downloaded_files`)
- Test: `tests/unit/test_browser_file_identity.py`

**Interfaces:**
- Consumes: `packages.utils.track_files.is_usable_track`.
- `_handle_completed_download(...) -> bool`; `_monitor_download_progress`
  sets `result['success']` from it.

- After the rename, the expected path is `song_path / f"{clean_track_name}.mp3"`
  as `clean_downloaded_filename` builds it (`track_name.replace('_', ' ').strip()`).
  Checked in this order: (1) `clean_downloaded_filename` must return that
  expected path; if it returns anything else (it returns the raw path when
  the target already exists or the rename raised), the reason is
  `not renamed`, whatever the target file holds. (2) `is_usable_track(expected)`
  must be True, else the reason is `not a usable MP3`. On either: ERROR
  naming the file and the reason, progress
  'failed', one stats failure `"Downloaded file unusable"`; the file is left
  where it is (no delete).
- `validate_audio_content` keeps running for its warnings; its result no
  longer decides anything.

- [ ] **Step 1: Failing tests:** `test_small_file_fails_track` (100 KiB with
  ID3 header), `test_html_body_fails_track` (`<html>` bytes ≥ 256 KiB),
  `test_rename_target_exists_fails_track` (`Drum Kit.mp3` pre-exists and is
  in the snapshot, a new raw Drum Kit file arrives → raw file untouched,
  track fails), each asserting one stats failure, `result['success']` False
  and `_handle_timeout` not called.
  `clean_downloaded_filename`'s own name cleaning is not changed (F15 is
  "validation errors ignored", F29 is "rename failure ignored").
- [ ] **Step 2: Run; expect FAIL.** **Step 3: Implement.** **Step 4: Full suite PASS.**
- [ ] **Step 5: Commit** `fix: a browser download that is unusable or not renamed fails the track (F15, F29)`.

### Task 4: stale dialog, key result, solo-check selectors (F16, F14, F20, F26)

**Files:**
- Modify: `packages/download_management/download_manager.py`
  (`_execute_download_click`, `_verify_track_selection_state`)
- Modify: `packages/track_management/track_manager.py` (`adjust_key`,
  `_is_solo_button_active_for_index`)
- Modify: `karaoke_automator.py:365-367` (log wording only)
- Test: `tests/unit/test_browser_small_fixes.py` (new)

- **F16:** before clicking download, if `.modal__overlay.is-open` is present,
  call `_check_and_handle_inline_popups()` once and re-check; if it is
  still open, raise `Exception("DOWNLOAD_DIALOG_STILL_OPEN")`, which
  `download_current_mix`'s existing handler turns into a failed track. The
  30 s wait after the click keeps going on timeout (unchanged): with Task 2
  only a correctly labelled file can be accepted, and failing early would
  leave a render in flight to land during the next track.
- **F14:** `adjust_key` returns False when the final key reads different
  from the target or cannot be read. The caller's WARNING becomes
  `⚠️ Could not confirm key {song_key:+d} after setting it; each browser
  download checks it again` (fix 4's `_ensure_mixer_state` is that check).
- **F20:** both solo checks build the track selector with
  `_build_indexed_track_selector(TRACK_ELEMENT_SELECTOR, index)` and read the
  caption with `TRACK_CAPTION_SELECTOR`, instead of `.track[data-index=…]`
  and `.track__caption`.
- **F26:** in `_verify_track_selection_state`, an exception while reading
  the other solo buttons sets `other_solos_inactive = False` (fail closed).

- [ ] **Step 1: Failing tests:**
  - `test_stale_dialog_closed_before_click`: `find_elements(overlay)` returns `[el]` then `[]`; the popup closer is called once and the button is clicked.
  - `test_stale_dialog_that_wont_close_fails_track`: overlay always present → `download_current_mix` returns False, button not clicked, one stats failure with `error_message="DOWNLOAD_DIALOG_STILL_OPEN"`.
  - `test_adjust_key_false_on_mismatch`: final key reads 1 for target 2 → False (today True).
  - `test_adjust_key_false_when_unreadable`: final read raises → False (today True).
  - `test_solo_check_uses_modern_markup`: driver returns elements only for `.custom__mixer-track-line[data-index='2']` and captions only for `.custom__mixer-track-caption-name` → `_verify_track_selection_state(name, 2)` and `track_manager._is_solo_button_active_for_index(2)` both True with an active solo button.
  - `test_other_solo_read_error_fails_check`: `find_elements("button.track__solo")` raises → `_verify_track_selection_state` False.
  The two "solo checks" are `DownloadManager._verify_track_selection_state`
  and `TrackManager._is_solo_button_active_for_index`. Selector constants:
  `TRACK_ELEMENT_SELECTOR = ".track, .custom__mixer-track-line"`,
  `TRACK_CAPTION_SELECTOR = ".track__caption, .custom__mixer-track-caption-name"`
  (`packages/configuration/selectors.py:34-35`); the builder is
  `track_manager._build_indexed_track_selector`. A failed solo check
  already blocks the download and fails the track
  (`_validate_pre_download_requirements`); F26 only changes which reads
  count as failed. `adjust_key`'s False doesn't stop the run: the caller
  logs a WARNING, and fix 4's per-download check fails the track if the key
  is wrong.
- [ ] **Step 2: Run; expect FAIL.** **Step 3: Implement.** **Step 4: Full suite PASS.**
- [ ] **Step 5: Commit** `fix: stale dialog, key result, solo-check selectors (F16, F14, F20, F26)`.

### Task 5: docs

- `docs/decisions.md`: new entry "2026-12-20: browser path file identity
  (Phase 4 step 1)" with the user's two choices and why, and F16's
  keep-going-on-timeout call.
- `docs/known-issues.md`: stray raw files (wrong-label) stay in the song
  folder until a retry claims them or the user deletes them; ambiguous
  track names fail browser downloads; the label format is the gate, so a
  site format change fails every browser download loudly.
- `docs/site-flow/2026-05-08-download-modal-flow.md`, new section
  "Downloaded filename": the format, the observed plain and `+2` variants
  (fix 4 runs A and B), the unobserved-but-handled Chrome ` (N)` and
  negative-key forms, and that the browser path's gate relies on it.
- `docs/architecture.md` § fallback/browser path: one paragraph on the gate.
- `CLAUDE.md`: test count.
- Doc-drift check over the claims these tasks changed.
- Commit `docs: Phase 4 step 1 (browser file identity)`.

## Smoke run (after gate 2)

`docs/validation/smoke-test-recipe.md` with `SMOKE_BROWSER_ONLY=1` and
`SMOKE_DOWNLOAD_FOLDER` set to a scratch folder; one song from `songs.yaml`
(the user's OK names it). PASS: every track `.mp3` present, no
`Unidentified download file` or `Downloaded file unusable` line, the final
summary's success line, exit 0, and `tools/audio_check.py match <scratch
song folder> <library song folder>` prints `PASS`. A keyed song is not
re-run here: fix 4's run A covered the `+2` name and Task 1's tests cover
its parsing.
