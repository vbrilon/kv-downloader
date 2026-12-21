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
   monitor must not also hit `_handle_timeout` (Task 2/3 tests assert one
   `record_track_completion` call).

---

### Task 1: label helpers for filenames and name lists

**Files:**
- Modify: `packages/download_management/direct_api/direct_downloader.py:129-213`
- Test: `tests/unit/test_track_labels.py` (new)

**Interfaces:**
- Produces: `extract_label_from_filename(fname: Optional[str]) -> Optional[str]`
  and `identify_track_name(label: Optional[str], names: Sequence[str]) -> Optional[int]`
  (returns a position in `names`), both module-level in `direct_downloader.py`.
- `extract_track_label(url)` becomes `extract_label_from_filename(extract_filename(url))`;
  `identify_track(label, mixer_tracks)` maps the result of
  `identify_track_name(label, [t.description for t in mixer_tracks])` back
  to `mixer_tracks[pos].index`. Their behaviour for every existing test is
  unchanged.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_track_labels.py`:
  - `test_plain_label`: `"Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3"` → `"Drum Kit"`.
  - `test_keyed_label_plus` / `test_keyed_label_minus`: `…(Bass_Custom_Backing_Track+2).mp3` → `"Bass"`; `…(Bass_Custom_Backing_Track-3).mp3` → `"Bass"`.
  - `test_chrome_duplicate_suffix`: `…(Bass_Custom_Backing_Track) (1).mp3` → `"Bass"`; also with `+2`.
  - `test_title_with_parentheses`: `Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3` → `"Bass"`.
  - `test_no_label`: `"Bass.mp3"`, `"song.mp3"`, `None`, `"x(Bass_Custom_Backing_Track).wav"` → `None`.
  - `test_identify_click_by_containment`: `identify_track_name("Click", ["Intro count Click", "Bass"])` → `0`.
  - `test_identify_punctuation`: `identify_track_name("Arr Electric Guitar", ["Arr. Electric Guitar", "Bass"])` → `0`.
  - `test_identify_exact_beats_containment`: `("Lead Vocal", ["Lead Vocal (ad lib)", "Lead Vocal"])` → `1`.
  - `test_identify_ambiguous`: `("Bass", ["Bass", "Bass"])` → `None`; `("Guitar", ["Electric Guitar", "Acoustic Guitar"])` → `None`.
  - `test_identify_unknown`: `("Kazoo", ["Bass"])` → `None`; `(None, ["Bass"])` → `None`.
- [ ] **Step 2: Run them; expect ImportError / FAIL** (`-k track_labels`).
- [ ] **Step 3: Implement.** Parse the stem (name without `.mp3`, case-insensitive):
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
- Consumes: Task 1's `extract_label_from_filename`, `identify_track_name`.
- Produces: `download_current_mix(..., song_track_names=None)`. When
  `song_track_names` is None (a caller that doesn't pass it), the gate
  compares the label against `[track_name]` alone.
- Automator helper `_song_track_names(song) -> list[str]`: names from the
  `self._song_tracks` entry whose song `is` this song; falls back to the
  entry with the same `url`; `[]` if none (then the gate uses `[track_name]`).

Behaviour of the monitor's file scan, per audio file that is not a
`.crdownload` and is < 300 s old, and is either new since the snapshot or
still has a raw name (the two existing conditions stay):

| Site label in the filename | Result |
|---|---|
| maps (Task 1) to the current track | accepted (today's rename and stats path) |
| maps to another track of the song | not accepted; one WARNING per file: `⚠️ <file> is '<other>', not '<current>': leaving it in place`; keep waiting |
| none, or ambiguous | **the track fails now**: ERROR `❌ <file> has no site track name (or an ambiguous one): not saving it as '<current>'`; the file is left in place; stats record one failure `"Unidentified download file"` |

- The snapshot moves before the click: `download_current_mix` takes
  `initial_files = self._get_initial_file_snapshot(song_path)` right before
  `_execute_download_action` and threads it to `_initialize_monitoring_context`
  (which stops taking its own).
- A file already renamed by an earlier track (e.g. `Bass.mp3`) has no raw
  name and is in the snapshot, so it is never considered (unchanged).

- [ ] **Step 1: Write the failing tests** (mocked driver, `tmp_path` song
  folder, real files ≥ 256 KiB with an `ID3` header; monitor called directly
  via `_monitor_download_progress` with `_wait_for_download_readiness` and
  `_wait_for_check_interval` patched to return at once):
  - `test_accepts_file_labelled_as_current_track`: raw `…(Drum_Kit_Custom_Backing_Track).mp3` for track "Drum Kit" → `Drum Kit.mp3` exists, `result['success']` True.
  - `test_click_label_matches_intro_count_click`: `(Click_Custom_Backing_Track)` with names `["Intro count Click", "Bass"]`, track "Intro count Click" → accepted.
  - `test_other_track_file_left_in_place`: a raw Bass file while monitoring "Drum Kit" (names include both) → Bass raw file untouched, no `Drum Kit.mp3`, one WARNING naming both; then a Drum Kit raw file appears on a later scan → accepted.
  - `test_unlabelled_file_fails_track`: a new `mystery.mp3` → `result['success']` False, file untouched, exactly one `record_track_completion(..., success=False, error_message="Unidentified download file")`, `_handle_timeout` not called.
  - `test_ambiguous_label_fails_track`: names `["Bass", "Bass"]`, file `(Bass_Custom_Backing_Track)` → fails as above.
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
  The track **succeeds only if** that path exists and `is_usable_track` is
  True. Otherwise: ERROR naming the file and the reason
  (`not renamed` — `clean_downloaded_filename` returned the raw path, e.g.
  the target exists or the rename raised — or `not a usable MP3`), progress
  'failed', one stats failure `"Downloaded file unusable"`; the file is left
  where it is (no delete).
- `validate_audio_content` keeps running for its warnings; its result no
  longer decides anything.

- [ ] **Step 1: Failing tests:** `test_small_file_fails_track` (100 KiB with
  ID3 header), `test_html_body_fails_track` (`<html>` bytes ≥ 256 KiB),
  `test_rename_target_exists_fails_track` (`Drum Kit.mp3` pre-exists and is
  in the snapshot, a new raw Drum Kit file arrives → raw file untouched,
  track fails), each asserting one stats failure and `result['success']` False.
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

- [ ] **Step 1: Failing tests:** `test_stale_dialog_closed_before_click`,
  `test_stale_dialog_that_wont_close_fails_track`,
  `test_adjust_key_false_on_mismatch`, `test_adjust_key_false_when_unreadable`,
  `test_solo_check_uses_modern_markup` (driver returns elements only for
  `.custom__mixer-track-line[data-index='2']`), `test_other_solo_read_error_fails_check`.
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
- `docs/site-flow/2026-05-08-download-modal-flow.md` (or the selectors
  doc, whichever describes the downloaded filename): the filename format
  with the three observed variants.
- `docs/architecture.md` § fallback/browser path: one paragraph on the gate.
- `CLAUDE.md`: test count.
- Doc-drift check over the claims these tasks changed.
- Commit `docs: Phase 4 step 1 (browser file identity)`.

## Smoke run (after gate 2)

Browser-only mode of `docs/validation/smoke-test-recipe.md`, one song from
`songs.yaml` (user's OK names it), scratch folder. PASS: all tracks, every
`Found` line followed by an accepted label, no `Unidentified`, audio match
against the library copy, exit 0.
