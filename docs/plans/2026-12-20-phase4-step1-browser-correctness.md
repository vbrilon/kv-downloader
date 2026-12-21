# Phase 4 step 1: the browser path saves a file only when its name says it is the track — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a browser (legacy Selenium) download is saved under a track's name
only when the site's own filename names that track (at the song's key) and
the file is a usable MP3; anything else fails the track instead of being
reported as a success. The filename proves which track was *requested*,
not what audio was rendered (`docs/investigations/2026-10-13-basket-503-shifted-audio.md`):
this plan closes the "wrong file renamed" form of F8, not a render shift
(see Known limits).

**Architecture:** the site names every browser download
`<Artist>_<Title>(<Track_Label>_Custom_Backing_Track).mp3`. The direct path
already parses that label (`direct_downloader.extract_track_label`) and maps
it to a track (`identify_track`). Task 1 factors those into
filename/name-list helpers; Task 2 makes the browser path's completion
monitor (`download_manager.py`) accept only a file new since a pre-click
snapshot whose label names the current track. Smaller fixes ride along.

**Tech Stack:** Python 3.14, Selenium, pytest with mocked drivers.

**Spec:** the user's choices, 2026-12-20 (recorded in Task 5): Phase 4
option 2 (`docs/decisions.md`, "2026-12-20: the legacy Selenium path's role
(Phase 4)"); a new file without a site label **fails the track**; a file
whose label names a **different** track is **left in place with a
warning**. Findings: F8, F14, F15, F16, F20, F26, F29 in
`docs/investigations/2026-12-19-codebase-review-findings.md`.

**Where the other concern-4 findings go** (the decision lists F14–F16,
F20, F26–F29, F33): F33 (start detection fires on any audio event) and a
bounded wait for a late render go to step 2 (timeouts), since both are
about how long the browser path waits; F28 (bare `except:`, invalid
`:contains` close selectors) goes to step 3, because most of that code is
on the deletion list; F27 (slow first solo after a reload) is speed, Phase 5.

## Context for a fresh reader

- Process terms: **gate 1** (adversarial review of this plan) and **gate 2**
  (code review of the built branch) are defined in
  `docs/plans/2026-12-19-REVIEW_PLAN.md` § "Review gates". The **ledger** is
  the executing-plans progress file
  (`.superpowers/sdd/<plan basename>/progress.md`); a **Ruling** is a
  ledger line recording a deviation from this plan and why.
- Earlier fixes: **fix 2** added `packages/utils/track_files.is_usable_track(path)`
  (regular file ≥ `MIN_TRACK_BYTES` = 256 KiB starting with an MP3
  header). **Fix 4** added `_ensure_mixer_state`, which reads the page's key
  and intro count before every browser download and fails the track if
  they're wrong; its smoke runs A (key +2) and B (key 0) are the source of
  the filenames below.
- Per-track browser flow (`download_manager.download_current_mix`,
  `packages/download_management/download_manager.py:219`): navigate if
  needed → solo check (`_validate_pre_download_requirements` →
  `_verify_track_selection_with_retry`) → `_execute_download_action(button,
  track_index)` (`:335`), which calls `_execute_download_click(button)`
  (`:172`: click, then wait ≤30 s for `.modal__overlay.is-open`, carrying on
  with a warning on timeout) → `file_manager.wait_for_download_to_start`
  (≤`FILE_OPERATION_MAX_WAIT` = 30 s; False → track fails "Download not
  detected") → a completion-monitor thread (`_completion_monitor_worker`)
  joined at once. The monitor waits for the dialog's readiness text, closes
  the dialog (`_check_and_handle_inline_popups`), then polls the song
  folder every 1–2 s for up to `DOWNLOAD_MAX_WAIT` = **90 s**
  (`packages/configuration/config.py:49`; the `# 5 minutes` comment at
  `download_manager.py:473` is stale).
- **F8 today** (`_find_new_completed_files`, `download_manager.py:754-804`):
  it accepts any audio file < 300 s old that is either new since the
  snapshot or still has a raw `Custom_Backing_Track` name ("EXISTING
  unprocessed"), and `clean_downloaded_filename` renames it to the current
  track. Identity is never checked. The snapshot is taken in the monitor
  thread **after** the click (`_initialize_monitoring_context`, `:467`), so
  a fast download is already in it; the "EXISTING unprocessed" clause exists
  only to catch those (fix 4 run B: 3 of 7 tracks). Taking the snapshot
  before the click makes such a file "new", so the clause is dropped.
- Real filenames (fix 4 runs, 2026-12-20):
  `Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3`;
  `…(Click_Custom_Backing_Track).mp3` for the page's "Intro count Click";
  `…(Arr_Electric_Guitar_Custom_Backing_Track).mp3` for "Arr. Electric
  Guitar"; at key +2 `…(Bass_Custom_Backing_Track+2).mp3`.
- `extract_track_label(url)` (`direct_downloader.py:139`) only accepts a
  stem ending `_custom_backing_track)`. `identify_track(label, mixer_tracks)`
  (`:183`) does exact match, then containment, each only when exactly one
  track matches; None means "unknown". Folding is `normalize_label` (`:172`).
- Track names: `discover_tracks` (`track_manager.py:149`) returns dicts
  `{'name', 'index', 'element'}`. The automator registers `(song, tracks)`
  in `self._song_tracks` (`karaoke_automator.py:871-875`) before any
  download. Both browser call sites (`karaoke_automator.py:769` in
  `_download_single_track`, `:967` in `_attempt_track_download`) use
  `track_name = self.sanitize_filename(track['name'])` (`:739`, `:950`),
  which replaces each of `<>:"/\|?*` with `_`.
- `FileManager._scan_directory_cached` caches a directory listing for 2 s
  (`file_manager.py:37`, `_cache_ttl`; cache dict `_path_cache`).
- Progress API: `self.progress_tracker.update_track_status(track_index, 'failed')`
  when `self.progress_tracker and track_index`. Stats API:
  `self.stats_reporter.record_track_completion(song_name, track_name, success=False, error_message=…)`.

## Global Constraints

- Shell/subagent safety rules from the global CLAUDE.md apply to every step.
- Tests: `/Users/victorbrilon/Code/kv-downloader/bin/python -m pytest tests/unit/ -q`
  from the worktree, output redirected to a file; lint:
  `/Users/victorbrilon/Code/kv-downloader/bin/ruff check <touched files>`
  adds no finding over `main` (to compare, write `git show main:<file>`
  into the scratchpad and run ruff on that copy).
- Unit tests that reach track-file code use `tmp_path` song folders passed
  in directly, or patch `DOWNLOAD_FOLDER` in both places
  (`docs/architecture.md` § "Testing & regressions").
- Monitor tests use the real file manager:
  `FileManagerAdapter(FileManager())` (`packages/di/adapters.py`), as
  `tests/unit/test_stuck_processing_regression.py:42-43` does. Patch
  `_wait_for_download_readiness` → True and `_wait_for_check_interval` with
  a `side_effect` that performs the test's next file event. (Task 2 makes
  the monitor list the folder uncached, so the new code needs no cache
  clearing; `FileManagerAdapter` keeps the real `FileManager` in
  `_file_manager`, `packages/di/adapters.py:27`, if a test needs it.)
- No deletions in this step (step 3 owns them, with the user's OK).
  `_does_file_match_track` and `track_match` stay, unused.
- Log lines name the track and the file; no URLs with query strings.

## Review Focus

1. **Chrome's duplicate-name suffix** `…Track) (1).mp3`: parsed (Task 1);
   a retry whose download lands as ` (1)` beside an old stray is new, so it
   is accepted (Task 2 test).
2. **Keyed names** `…Track+2)` and `…Track-3)` parse to `(label, key)`
   (Task 1). The negative form is not observed live; a song at a negative
   key whose site suffix differs would fail every browser track, loudly,
   with the detail `key suffix <seen>, expected <key>`.
3. **Track names with `<>:"/\|?*`**: the gate compares the sanitized
   `track_name` with sanitized names, so the target is found (Task 2 test
   with `Bass / Synth`).
4. **A late file from an earlier track** lands while the next track is
   monitored: `other`, left in place with one WARNING per file; the current
   track keeps waiting (Task 2 test). Files present before this track's
   click are never considered, so a stray can't fail a later track.
5. **Each failure is recorded once** in stats: a gate failure inside the
   monitor must not also hit `_handle_timeout` (Task 2/3 tests assert one
   `record_track_completion` call and no `_handle_timeout`).

Added beyond the user's two choices (recorded in Task 5): (a) the
filename's key suffix must equal the song's key; (b) a label that names no
track, or several, fails the track (the direct path accepts that case with
a warning, `direct_downloader.py:491-499`; the browser path has no hash to
fall back on).

## Known limits (go to `docs/known-issues.md` in Task 5)

- **Render shift.** If a browser track fails while its render is still in
  flight (dialog never opened, "Download not detected" after ~60 s, or the
  90 s monitor timeout), the next track is clicked with that render
  pending. If the site then shifts audio as basket.php did on 2026-10-13,
  the next file is labelled correctly with the wrong audio, and the gate
  passes it. Not observed on the browser path. Step 2 adds a bounded wait
  for the late file before the next click.
- Strays (`other`, unidentified-but-not-failing) stay in the song folder
  under their raw names until the user deletes them. While one is there,
  `wait_for_download_to_start` returns at once for later tracks
  (`file_manager.py:307-313`, F33; step 2); the monitor still gates.

---

### Task 1: label helpers for filenames and name lists

**Files:**
- Modify: `packages/download_management/direct_api/direct_downloader.py:129-213`
- Test: `tests/unit/test_track_labels.py` (new)

**Interfaces — produces, module-level in `direct_downloader.py`:**
- `parse_download_filename(fname: Optional[str]) -> Optional[tuple[str, int]]`:
  `(label, key)`, or None when the name has no site label. `label` has `_`
  turned into spaces, stripped, case kept (as `extract_track_label` does);
  `key` is the `[+-]\d+` suffix as an int, 0 when absent.
- `identify_track_name(label: Optional[str], names: Sequence[str]) -> Optional[int]`:
  a position in `names`; `identify_track`'s exact-then-containment rules on
  `normalize_label`-folded text, unique-only.
- `extract_track_label(url)`: `parse_download_filename(extract_filename(url))`,
  returning the label only when the key is 0, else None. Same result as
  today for every CDN URL observed (none has a key suffix or a ` (N)`).
  `identify_track` delegates to `identify_track_name` and maps the position
  to `mixer_tracks[pos].index`. `tests/unit/test_direct_downloader.py:446-522`
  stays green unchanged.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_track_labels.py`:
  - `test_plain_label`: `"Creedence_Clearwater_Revival_Fortunate_Son(Drum_Kit_Custom_Backing_Track).mp3"` → `("Drum Kit", 0)`.
  - `test_keyed_label_plus` / `test_keyed_label_minus`: `…(Bass_Custom_Backing_Track+2).mp3` → `("Bass", 2)`; `…(Bass_Custom_Backing_Track-3).mp3` → `("Bass", -3)`.
  - `test_chrome_duplicate_suffix`: `…(Bass_Custom_Backing_Track) (1).mp3` → `("Bass", 0)`; `…(Bass_Custom_Backing_Track+2) (12).mp3` → `("Bass", 2)`.
  - `test_title_with_parentheses`: `Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3` → `("Bass", 0)`.
  - `test_no_label`: `"Bass.mp3"`, `"song.mp3"`, `None`, `"x(Bass_Custom_Backing_Track).wav"`, `"Jimmy_Eat_World_The_Middle(Custom_Backing_Track-1).mp3"` → `None`.
  - `test_direct_path_keyed_url_still_none`: `extract_track_label("https://c/sl/k/abc/x(Bass_Custom_Backing_Track+2).mp3")` → `None`.
  - `test_identify_click_by_containment`: `identify_track_name("Click", ["Intro count Click", "Bass"])` → `0`.
  - `test_identify_punctuation`: `("Arr Electric Guitar", ["Arr. Electric Guitar", "Bass"])` → `0`.
  - `test_identify_exact_beats_containment`: `("Lead Vocal", ["Lead Vocal (ad lib)", "Lead Vocal"])` → `1`.
  - `test_identify_ambiguous`: `("Bass", ["Bass", "Bass"])` → `None`; `("Guitar", ["Electric Guitar", "Acoustic Guitar"])` → `None`.
  - `test_identify_unknown`: `("Kazoo", ["Bass"])` → `None`; `(None, ["Bass"])` → `None`.
- [ ] **Step 2: Run them; expect ImportError / FAIL.**
- [ ] **Step 3: Implement** `parse_download_filename`: take the name without
  `.mp3` (case-insensitive; other extensions → None); strip one trailing
  ` \(\d+\)`; require the rest to end, case-insensitively, with
  `_custom_backing_track`, an optional `[+-]\d+`, and `)`; then the existing
  backward paren-depth walk finds the opening `(`. An empty label → None.
  Lift `identify_track`'s body into `identify_track_name`.
- [ ] **Step 4: Run the new tests and `tests/unit/test_direct_downloader.py`; expect PASS.**
- [ ] **Step 5: Commit** `feat: label helpers for browser filenames (keyed, Chrome duplicates)`.

### Task 2: the browser path accepts only a new file labelled as the current track (F8)

**Files:**
- Modify: `packages/download_management/download_manager.py`
  (`download_current_mix`, `_monitor_download_completion`,
  `start_completion_monitoring`, `_completion_monitor_worker`,
  `_initialize_monitoring_context`, `_get_initial_file_snapshot`,
  `_monitor_download_progress`, `_check_for_new_downloads`,
  `_find_new_completed_files`; new `classify_download`)
- Modify: `karaoke_automator.py` (`_song_track_names`; call sites `:769`, `:967`)
- Test: `tests/unit/test_browser_file_identity.py` (new)
- Update (existing tests, see Step 4): `tests/unit/test_stuck_processing_regression.py`,
  `tests/unit/test_completion_debug.py`, `tests/unit/test_key_folders.py`,
  `tests/unit/test_unit_comprehensive.py`, `tests/unit/test_automation_workflow.py`

**Interfaces:**
- Consumes: Task 1's `parse_download_filename`, `identify_track_name`.
- `download_current_mix(..., song_name=None, song_track_names=None)`;
  `key_adjustment` (passed by both callers, unused today) becomes the
  expected key.
- New keyword-only parameters, default None, appended last:
  `initial_files` on `_monitor_download_completion`,
  `start_completion_monitoring`, `_completion_monitor_worker`,
  `_initialize_monitoring_context` (None → take the snapshot there, as
  today); `gate` (a dict `{'names': list[str], 'expected_key': int}`) on the
  same four (None → `{'names': [track_name], 'expected_key': 0}`).
- Monitoring context gains `context['names']`, `context['expected_key']`,
  `context['warned']` (a `set` of file names already warned about).
- `classify_download(fname: str, track_name: str, names: list[str], key: int) -> tuple[str, str]`,
  module-level in `download_manager.py`: `("match" | "other" | "unidentified", detail)`.
- `_find_new_completed_files(song_path, track_name, initial_files) -> list[Path]`:
  audio files (`file_manager._is_audio_file`) not in `initial_files`, with
  no sibling `<name>.crdownload` (the "EXISTING unprocessed" clause and the
  300 s age test go).
- `_check_for_new_downloads(context) -> tuple[Optional[Path], list[Path]]`:
  `(accepted, unidentified)`.
- `_get_initial_file_snapshot(song_path)` and `_find_new_completed_files`
  both list the folder **directly** (`song_path.iterdir()`, regular files
  only), not through `_scan_directory_cached`: its 2 s cache could hand
  track B's snapshot track A's pre-rename listing, so `A.mp3` would look
  new and unlabelled and fail B. The snapshot keeps every file for which
  `file_manager._is_audio_file` is true (so `.m4a` too; today it lists
  `.mp3 .aif .wav` only). Test `test_snapshot_sees_rename_made_just_before`:
  list the folder through `_scan_directory_cached` (warming the cache),
  rename a raw file to `Drum Kit.mp3`, snapshot at once → contains
  `Drum Kit.mp3`, not the raw name.
- Automator `_song_track_names(song) -> list[str]`:
  `[self.sanitize_filename(t['name']) for t in tracks]` for the `(s, tracks)`
  pair in `self._song_tracks` with `s is song`, else the first with
  `s['url'] == song['url']`, else `[]`. Both call sites pass
  `song_track_names=self._song_track_names(song)`.
  `download_current_mix` builds `gate = {'names': song_track_names or [track_name], 'expected_key': key_adjustment or 0}`.

**The gate (`classify_download`).** The target is `names.index(track_name)`
when present. When absent (only a caller that omits `song_track_names`,
e.g. older tests; both production call sites pass a list containing it),
log one WARNING per track `gate has no song track list for '<track>'` and
match by exact folded equality only (`normalize_label(label) ==
normalize_label(track_name)`), never containment: in a one-name list
containment would accept `(Bass_…)` as `Synth Bass`. Anything else is
`unidentified`. Test: `test_fallback_without_names_is_exact_only`
(`(Bass_Custom_Backing_Track)` for track "Synth Bass", no names →
`unidentified`).

| Filename | Class | detail |
|---|---|---|
| `parse_download_filename` → None | `unidentified` | `no site track name` |
| label, `identify_track_name` → None | `unidentified` | `label '<l>' names no track` / `…names several tracks` |
| label maps to a position ≠ target | `other` | the other track's name |
| maps to the target, key suffix ≠ expected key | `unidentified` | `key suffix <+k>, expected <+e>` |
| maps to the target, key suffix = expected key | `match` | `''` |

**The scan** (`_check_for_new_downloads`, each poll): for each file from
`_find_new_completed_files`, classify it.
- `match` → candidate. Several candidates (e.g. a file and its ` (1)`
  duplicate): accept the one with the newest mtime; WARNING once for each
  other, left in place.
- `other` → WARNING once per file per track:
  `⚠️ <file> is '<other>', not '<current>': leaving it in place`.
- `unidentified` → collected. If the poll also has a candidate, each gets
  one ERROR `❌ <file>: <detail>; leaving it in place` and the candidate is
  accepted. If not, `_monitor_download_progress` **fails the track**:
  ERROR `❌ <file> has no usable site track name (<detail>): not saving it
  as '<current>'`; file left in place; progress 'failed'; exactly one stats
  failure `"Unidentified download file"`; `_handle_timeout` not called;
  `result['success']` False.

The snapshot moves before the click: `download_current_mix` calls
`initial_files = self._get_initial_file_snapshot(song_path)` right before
`_execute_download_action` and passes it down. Until Task 3 changes its
signature, `_monitor_download_progress` passes `[accepted]` to
`_handle_completed_download` and sets `result['success'] = True` after it,
as today.

- [ ] **Step 1: Write the failing tests** (Global Constraints' monitor
  fixture; files ≥ 256 KiB starting `ID3`; `track_index=1`):
  - `test_accepts_file_labelled_as_current_track`: new raw `…(Drum_Kit_Custom_Backing_Track).mp3`, track "Drum Kit" → `Drum Kit.mp3` exists, `result['success']` True.
  - `test_click_label_matches_intro_count_click`: `(Click_Custom_Backing_Track)`, names `["Intro count Click", "Bass"]`, track "Intro count Click" → accepted.
  - `test_sanitized_track_name_is_found`: names `["Bass _ Synth", "Drum Kit"]` (sanitized), track "Bass _ Synth", file `(Bass_Synth_Custom_Backing_Track)` → accepted.
  - `test_other_track_file_left_in_place`: first poll a new raw Bass file, track "Drum Kit", names both → Bass file untouched, one WARNING naming both; the wait side effect then creates a raw Drum Kit file → accepted; still one WARNING.
  - `test_unlabelled_file_fails_track`: new `mystery.mp3` → `result['success']` False, file untouched, exactly one `record_track_completion(..., success=False, error_message="Unidentified download file")`, `_handle_timeout` not called.
  - `test_ambiguous_label_fails_track`: names `["Bass", "Bass"]`, file `(Bass_Custom_Backing_Track)` → fails as above.
  - `test_unknown_label_fails_track`: `(Kazoo_Custom_Backing_Track)`, names `["Bass", "Drum Kit"]` → fails as above.
  - `test_wrong_key_suffix_fails_track`: expected key 0, file `(Drum_Kit_Custom_Backing_Track+2)` → fails, ERROR contains `key suffix +2, expected +0`; expected key 2 → accepted.
  - `test_files_present_before_click_are_ignored`: `mystery.mp3`, a raw Bass file and a raw Drum Kit file are in `initial_files`; monitoring "Drum Kit" → none touched, no failure, no WARNING; a new ` (1)` Drum Kit file is then accepted.
  - `test_match_wins_over_unidentified_in_same_poll`: new raw Drum Kit file and new `mystery.mp3` → accepted; one ERROR about `mystery.mp3`.
  - `test_duplicate_candidates_newest_wins`: `…(Drum_Kit_Custom_Backing_Track).mp3` and `… (1).mp3` (newer mtime via `os.utime`) → the ` (1)` file becomes `Drum Kit.mp3`; the other stays; one WARNING.
  - `test_classify_download_table`: each table row.
  - `test_snapshot_taken_before_click`: real `download_current_mix` with `_navigate_and_find_download_button`, `_validate_pre_download_requirements` patched; `_execute_download_action` patched to create a raw Drum Kit file; `start_completion_monitoring` patched to capture kwargs → captured `initial_files` lacks that file.
  - `test_automator_passes_song_track_names`: `make_automator()` (`tests/automator_helpers.py`), `_song_tracks = [(song, [{'name': 'Bass / Synth', 'index': '0'}, {'name': 'Drum Kit', 'index': '1'}])]`; `a.download_manager.sanitize_filesystem_name.side_effect = lambda n: n.replace('/', '_')` (the helper stubs it as identity, `tests/automator_helpers.py:31`); a `DOWNLOAD_FOLDER` fixture like `library` in `tests/unit/test_key_folders.py:22-27` (`_download_single_track` checks for an existing file first); `_download_single_track(song, track, 0)` calls `download_current_mix` with `song_track_names=["Bass _ Synth", "Drum Kit"]`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** per the interfaces, table and scan rules. Fix the
  stale `# 5 minutes` comment at `:473`.
- [ ] **Step 4: Update existing tests**, each as a ledger Ruling (old
  behaviour → new contract):
  - `test_stuck_processing_regression.py` (calls at `:88,132,176,194,231,246`):
    the "stuck in processing" cause was a file landing before the
    post-click snapshot. Rewrite the four tests to the new contract: a file
    created after the pre-click snapshot (passed as `initial_files`) is
    found on the first scan; a raw file already in `initial_files` is not.
  - `test_completion_debug.py` (`:30,64,91,115`): `_check_for_new_downloads`
    mocks return `(None, [])` / `(path, [])`; `_handle_completed_download`
    mocks return `True`.
  - `test_key_folders.py:76,84,91`: unchanged calls still work (new params
    default None); assert the context has `names == ["Bass"]`.
  - `test_unit_comprehensive.py:300-307, 365-372`: give the `Mock()` file
    manager `_get_file_info.return_value = {'exists': False}`; the stubs read
    `result` by keyword or position as the new signature passes it.
  - `test_automation_workflow.py:321-328`: add `song_track_names=…` to the
    expected kwargs.
  Then the full suite: PASS.
- [ ] **Step 5: Commit** `fix: browser path saves a file only when its site label names the track (F8)`.

### Task 3: a bad or unrenamed file fails the track (F15, F29)

**Files:**
- Modify: `packages/download_management/download_manager.py`
  (`_handle_completed_download`; `_identify_files_needing_cleanup`)
- Test: `tests/unit/test_browser_file_identity.py`

**Interfaces:**
- `_handle_completed_download(accepted: Path, context, track_index) -> bool`
  (strict bool); `_monitor_download_progress` sets `result['success']` from it.

- The accepted file is renamed with `clean_downloaded_filename(path,
  track_name)` (unchanged). `_identify_files_needing_cleanup`'s raw-name
  test becomes case-insensitive, matching `classify_download`. Success
  requires, in order: (1) the returned path differs from the accepted
  path, else reason `not renamed` (it returns the input when the target
  exists or the rename raised); (2) `is_usable_track(returned)`, else
  reason `not a usable MP3`. On failure: ERROR naming the file and reason,
  progress 'failed', one stats failure `"Downloaded file unusable"`, file
  left where it is, `_handle_timeout` not called.
- `validate_audio_content` keeps running for its warnings only; update its
  docstring to say it never decides success.

- [ ] **Step 1: Failing tests:** `test_small_file_fails_track` (100 KiB with
  `ID3`), `test_html_body_fails_track` (`<html>` bytes ≥ 256 KiB),
  `test_rename_target_exists_fails_track` (`Drum Kit.mp3` in `initial_files`,
  a new raw Drum Kit file arrives → raw file untouched, track fails
  `not renamed`), each asserting one stats failure, `result['success']`
  False and no `_handle_timeout`.
- [ ] **Step 2: Run; expect FAIL.** **Step 3: Implement.** **Step 4: Full suite PASS.**
- [ ] **Step 5: Commit** `fix: a browser download that is unusable or not renamed fails the track (F15, F29)`.

### Task 4: stale dialog, key result, solo-check selectors (F16, F14, F20, F26)

**Files:**
- Modify: `packages/download_management/download_manager.py`
  (`_execute_download_click`, `_verify_track_selection_state`)
- Modify: `packages/track_management/track_manager.py` (`adjust_key`,
  `_is_solo_button_active_for_index`)
- Modify: `karaoke_automator.py:365-367` (log wording)
- Test: `tests/unit/test_browser_small_fixes.py` (new); update
  `tests/unit/test_automation_workflow.py:239` (asserts the old warning text)

- **F16:** before clicking, if `find_elements(DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR)`
  is non-empty, call `_check_and_handle_inline_popups()` once and re-check;
  still open → `raise Exception("DOWNLOAD_DIALOG_STILL_OPEN")`, which
  `download_current_mix`'s handler (`:258-277`) turns into a failed track
  with that stats message. The 30 s wait after the click still carries on
  with a warning: with Task 2 only a correctly labelled new file can be
  accepted, and giving up early would leave a render in flight.
- **F14:** `adjust_key` returns False when the final key reads different
  from the target or can't be read. The caller's WARNING becomes
  `⚠️ Could not confirm key {song_key:+d} after setting it; each browser
  download checks it again`. Not a run stopper: `_ensure_mixer_state` (fix 4)
  fails any track whose page key is wrong.
- **F20:** `DownloadManager._verify_track_selection_state` and
  `TrackManager._is_solo_button_active_for_index` find the track with
  `_build_indexed_track_selector(TRACK_ELEMENT_SELECTOR, index)`
  (`track_manager.py:70`; selectors `packages/configuration/selectors.py:34-35`)
  and the caption with `TRACK_CAPTION_SELECTOR`.
- **F26:** in `_verify_track_selection_state`, an exception while reading
  the other solo buttons sets `other_solos_inactive = False`.

- [ ] **Step 1: Failing tests:**
  - `test_stale_dialog_closed_before_click`: overlay lookup returns `[el]` then `[]` → closer called once, button clicked.
  - `test_stale_dialog_that_wont_close_fails_track`: overlay always present → `download_current_mix` False, not clicked, one stats failure `error_message="DOWNLOAD_DIALOG_STILL_OPEN"`.
  - `test_adjust_key_false_on_mismatch` (final read 1, target 2) and `test_adjust_key_false_when_unreadable` (final read raises): False. The first and final reads use different XPaths on `pitch_container.find_element` (`track_manager.py:780`, `:847`); key the mock's `side_effect` on the XPath.
  - `test_solo_check_uses_modern_markup`: the mock driver's `find_elements(By.CSS_SELECTOR, sel)` returns the track element when `".custom__mixer-track-line[data-index='2']" in sel` (the builder returns one comma-joined string), and the caption lookup answers when `".custom__mixer-track-caption-name" in sel` → both checks True with an active solo button.
  - `test_other_solo_read_error_fails_check`: `find_elements("button.track__solo")` raises → `_verify_track_selection_state` False.
- [ ] **Step 2: Run; expect FAIL.** **Step 3: Implement; update `test_automation_workflow.py:239` to the new text.** **Step 4: Full suite PASS.**
- [ ] **Step 5: Commit** `fix: stale dialog, key result, solo-check selectors (F16, F14, F20, F26)`.

### Task 5: docs

- **New** `docs/site-flow/download-filename-format.md`: the site's download
  filename (format; observed plain and `+2`; handled but unobserved Chrome
  ` (N)` and negative key; the unlabelled `(Custom_Backing_Track-1)` fixture
  form), who parses it (`parse_download_filename`) and which gates rely on
  it. CLAUDE.md doc-index row in the same commit ("Parsing or matching a
  downloaded file's name / the server's track label"). Replace the restated
  format in `docs/investigations/2026-07-30-wrong-track-audio.md` (~:60),
  `docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md`
  (~:50) and `docs/site-flow/2026-05-09-mixer-state-capture.md:123-126`
  with a link; the last one's "would not find a label" sentence becomes
  "parses it, but `extract_track_label` returns None at a key by design".
- `docs/decisions.md`, new entry "2026-12-20: browser path file identity
  (Phase 4 step 1)": the user's two choices; additions (a) key suffix and
  (b) unknown/ambiguous label fails; files present before the click are
  ignored (the "EXISTING unprocessed" clause goes); F16 carries on after a
  slow dialog; where F27/F28/F33 went. It supersedes the reason in fix 4's
  item 2 ("defeats the label check") for the parser half only; keyed songs
  stay browser-only for the other reasons there.
- `docs/known-issues.md`: the two Known limits above (render shift;
  strays), linking the existing "Found existing download file" note
  instead of restating it; a song at a negative key fails every browser
  track if the site's suffix isn't `-N`. Conversely, if a `-N` suffix is a
  duplicate counter rather than a key (old test fixtures show
  `(Custom_Backing_Track-1)`, and the cleanup comment in
  `file_manager.py` mentions `(Drum_Kit_Custom_Backing_Track-1)`; origin
  unknown), a correct key-0 file named that way fails with `key suffix -1,
  expected +0`: loud, and the entry says what it means. Smoke run B
  settles the negative-key form.
- Drift the findings doc ties to this code (§ "Doc drift found"):
  `docs/architecture.md` "audio validation confirms" (~:229) and
  "Cross-mode detection" (~:224) plus one paragraph on the gate;
  `docs/investigations/2026-10-13-basket-503-shifted-audio.md` § Fix (F16);
  `docs/site-flow/selectors.md` track row (F20).
- `CLAUDE.md`: test count. Then the doc-drift skill over the changed claims.
- Commit `docs: Phase 4 step 1 (browser file identity)`.

## Smoke runs (after gate 2), each with the user's OK naming the song

`docs/validation/smoke-test-recipe.md` with `SMOKE_BROWSER_ONLY=1` and
`SMOKE_DOWNLOAD_FOLDER` set to a scratch folder.
- **Run A:** one song from `songs.yaml` at key 0. PASS: every track `.mp3`
  present, no `Unidentified download file` / `Downloaded file unusable`
  line, the summary's success line, exit 0, and `tools/audio_check.py match
  <scratch song folder> <library song folder>` prints `PASS`.
- **Run B (optional, asks separately):** the same song at key −1, to see
  the site's negative suffix. PASS: tracks present in `<name> (-1)`, or a
  clean `key suffix … expected -1` failure that documents the real suffix.
  Afterwards run it at key 0 once more, or note that the site now
  remembers −1 for that song (fix 4: the next key-0 run clicks it back).

Results go in the decisions entry and `download-filename-format.md`.

## Finish

Delete this plan; update `docs/plans/2026-12-19-REVIEW_PLAN.md`'s STATUS
line (step 1 merged; next: step 2, timeouts); `HANDOFF.md`.
