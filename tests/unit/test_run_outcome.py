"""The end-of-run summary tells the truth: every expected track not on disk
as <track>.mp3, and every song that couldn't be processed, is named, and the
success line prints only when nothing is.

Plan: docs/plans/2026-12-20-honest-reporting.md (findings F1-F4, F13, F24,
F25 in docs/investigations/2026-12-19-codebase-review-findings.md).
"""

import logging
from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException

import karaoke_automator
from packages.download_management.direct_api.direct_downloader import MixGenTimeout
from packages.progress.stats_reporter import StatsReporter
from packages.utils.bot_challenge import BotChallengeError
from packages.utils.track_files import clear_set_aside_record, set_aside, set_aside_this_run
from tests.automator_helpers import BASS, DRUMS, FAKE_MP3, SONG, make_automator, write_track

SUCCESS = "All tracks downloaded successfully"

_REAL_IGNORE_SIGNALS = karaoke_automator._ignore_signals


@pytest.fixture(autouse=True)
def _keep_pytest_interruptible(monkeypatch):
    """run_automation ignores SIGINT/SIGTERM once interrupted; in a test that
    would make the pytest process itself ignore Ctrl-C."""
    ignore = Mock()
    monkeypatch.setattr(karaoke_automator, "_ignore_signals", ignore)
    return ignore


@pytest.fixture
def song_dir(tmp_path, monkeypatch):
    import packages.configuration.config as cfg

    monkeypatch.setattr(cfg, "DOWNLOAD_FOLDER", str(tmp_path))
    folder = tmp_path / SONG["name"]
    folder.mkdir()
    return folder


@pytest.fixture
def automator():
    return make_automator()


def _missing_names(a):
    return [track["name"] for _song, track, _reason in a._final_missing]


# --- Task 2: the disk check is the summary's truth --------------------------


def test_direct_api_failure_is_listed_with_its_reason(automator, song_dir, capsys):
    write_track(song_dir / "Drum Kit.mp3")
    automator._register_song_tracks(SONG, [DRUMS, BASS])
    downloader = Mock()
    downloader.download_track.side_effect = MixGenTimeout("slow")
    automator._download_single_track_direct_api(SONG, BASS, 0, downloader, song_dir)

    automator._flag_missing_track_files()

    assert _missing_names(automator) == ["Bass"]
    assert "slow" in automator._final_missing[0][2]
    assert automator._display_failure_summary() is False
    assert SUCCESS not in capsys.readouterr().out


def test_cascade_skipped_track_is_listed(automator, song_dir):
    automator._register_song_tracks(SONG, [BASS])
    automator._record_skip_due_to_cascade_abort(SONG, BASS)

    automator._flag_missing_track_files()

    assert _missing_names(automator) == ["Bass"]
    assert "consecutive" in automator._final_missing[0][2]


def test_cascade_skip_of_a_track_already_on_disk_counts_as_present(automator, song_dir):
    write_track(song_dir / "Bass.mp3")
    automator._register_song_tracks(SONG, [BASS])

    automator._record_skip_due_to_cascade_abort(SONG, BASS)
    automator._flag_missing_track_files()

    automator.stats.record_track_completion.assert_called_once_with(
        SONG["name"], "Bass", success=True, file_size=len(FAKE_MP3))
    automator.stats.mark_track_failed.assert_not_called()
    assert automator._final_missing == []


def test_counted_downloaded_but_file_gone_is_listed(automator, song_dir):
    automator._register_song_tracks(SONG, [BASS])
    automator._mark_downloaded(SONG, BASS)

    automator._flag_missing_track_files()

    assert automator._final_missing == [(SONG, BASS, "no .mp3 at end of run")]


def test_stats_get_the_sanitized_name(automator, song_dir, capsys):
    synth = {"name": "Synth 1/2", "index": 3}
    automator.download_manager.sanitize_filesystem_name.side_effect = (
        lambda n: n.replace("/", "_"))
    automator._register_song_tracks(SONG, [synth])

    automator._flag_missing_track_files()
    automator._display_failure_summary()

    automator.stats.mark_track_failed.assert_called_once_with(
        SONG["name"], "Synth 1_2", 3, "no .mp3 at end of run")
    assert "Synth 1/2" in capsys.readouterr().out


def test_all_files_present_prints_success(automator, song_dir, capsys):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._flag_missing_track_files()

    assert automator._display_failure_summary() is True
    assert f"✅ {SUCCESS}!" in capsys.readouterr().out


def test_tracks_beyond_max_tracks_are_not_expected(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    automator.max_tracks_per_song = 1
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._flag_missing_track_files()

    assert automator._final_missing == []


def test_song_is_registered_before_its_tracks_download(automator):
    calls = []
    for step in (
        "_start_song_tracking",
        "_register_song_tracks",
        "_setup_mixer_controls",
        "_prepare_song_folder",
        "_download_all_tracks",
        "_queue_missing_track_files",
        "_retry_song_failures",
        "_finish_song_processing",
    ):
        setattr(automator, step, lambda *a, _s=step: calls.append(_s))

    automator._process_song_with_tracks(SONG, [DRUMS], 0)

    assert calls.index("_start_song_tracking") < calls.index("_register_song_tracks")
    assert calls.index("_register_song_tracks") < calls.index("_download_all_tracks")


def test_song_failure_alone_makes_summary_unclean(automator, capsys):
    automator._song_failures = [(SONG, "no tracks found")]

    assert automator._display_failure_summary() is False
    out = capsys.readouterr().out
    assert "Test Song" in out and "no tracks found" in out
    assert SUCCESS not in out


def test_flag_error_makes_summary_unclean(automator, capsys):
    automator._flag_error = "volume gone"

    assert automator._display_failure_summary() is False
    assert "COULD NOT CHECK FILES" in capsys.readouterr().out


def test_abort_reason_makes_summary_unclean(automator, capsys):
    automator._abort_reason = "interrupted"

    assert automator._display_failure_summary() is False
    out = capsys.readouterr().out
    assert "RUN STOPPED EARLY" in out
    assert SUCCESS not in out


def test_flagging_twice_lists_each_track_once(automator, song_dir):
    automator._register_song_tracks(SONG, [BASS])

    automator._flag_missing_track_files()
    automator._flag_missing_track_files()

    assert _missing_names(automator) == ["Bass"]


# --- Task 3: song-level failures; only the run-stoppers stop the run --------


def _stub_run(a, songs):
    a._setup_automation_session = lambda: True
    a.load_songs_config = lambda: songs
    a._generate_final_reports = Mock()


SONG2 = {"name": "Song Two", "url": "https://example.com/song-two", "key": 0}
SONG3 = {"name": "Song Three", "url": "https://example.com/song-three", "key": 0}


def test_song_error_is_recorded_and_next_song_runs(automator):
    _stub_run(automator, [SONG, SONG2])
    seen = []

    def process(song):
        seen.append(song["name"])
        if song is SONG:
            raise RuntimeError("boom")

    automator._process_single_song = process

    assert automator.run_automation() is False
    assert seen == ["Test Song", "Song Two"]
    assert [(s["name"], "boom" in r) for s, r in automator._song_failures] == [("Test Song", True)]


@pytest.mark.parametrize("stopper, cause, rest", [
    (InvalidSessionIdException("gone"), "browser closed", "not attempted (browser closed)"),
    (BotChallengeError("bot check"), "bot check not solved", "not attempted (bot check)"),
])
def test_run_stopper_stops_the_run(automator, stopper, cause, rest):
    _stub_run(automator, [SONG, SONG2, SONG3])
    seen = []

    def process(song):
        seen.append(song["name"])
        if song is SONG2:
            raise stopper

    automator._process_single_song = process
    automator._retry_all_failures = Mock()
    automator.failed_downloads.append({"song": SONG, "track": BASS, "attempt": 2, "reason": "x"})

    assert automator.run_automation() is False
    assert seen == ["Test Song", "Song Two"]
    automator._retry_all_failures.assert_not_called()
    reasons = {s["name"]: r for s, r in automator._song_failures}
    assert reasons["Song Two"].startswith(cause)
    assert reasons["Song Three"] == rest


def test_no_tracks_found_is_a_song_failure(automator):
    automator._verify_login_session = lambda: True
    automator.get_available_tracks = lambda url: []

    automator._process_single_song(SONG)

    assert [(s["name"], r) for s, r in automator._song_failures] == [("Test Song", "no tracks found")]


def test_no_tracks_found_leaves_one_stats_entry(automator):
    automator.stats = StatsReporter()

    automator._handle_no_tracks_found(SONG)

    assert len(automator.stats.songs_data) == 1
    entry = automator.stats.songs_data[0]
    assert entry["song_failure"] == "no tracks found"
    assert entry["status"] == "failed"


def test_relogin_failure_is_a_song_failure(automator):
    automator._verify_login_session = lambda: False
    automator.get_available_tracks = Mock()

    assert automator._process_single_song(SONG) is False
    automator.get_available_tracks.assert_not_called()
    assert [r for _s, r in automator._song_failures] == ["re-login failed"]


@pytest.mark.parametrize("method", ["_download_single_track", "_attempt_track_download"])
def test_browser_download_reraises_chrome_gone(automator, song_dir, method):
    automator.ensure_only_track_active = Mock()
    automator.solo_track = Mock(return_value=True)
    automator.download_manager.download_current_mix.side_effect = NoSuchWindowException("closed")

    with pytest.raises(NoSuchWindowException):
        getattr(automator, method)(SONG, BASS, 0)


def test_song_that_raises_lists_only_its_unfinished_tracks(automator, song_dir):
    _stub_run(automator, [SONG])
    automator._verify_login_session = lambda: True
    automator.get_available_tracks = lambda url: [DRUMS, BASS]

    def download_all(song, tracks, key):
        write_track(song_dir / "Drum Kit.mp3")
        raise RuntimeError("mid-song")

    automator._download_all_tracks = download_all

    assert automator.run_automation() is False
    assert _missing_names(automator) == ["Bass"]
    assert [(s["name"], "mid-song" in r) for s, r in automator._song_failures] == [("Test Song", True)]


def test_outer_exception_prints_no_success_line(automator, capsys):
    _stub_run(automator, [SONG])
    automator._process_single_song = lambda song: None
    automator.failed_downloads.append({"song": SONG, "track": BASS, "attempt": 2, "reason": "x"})
    automator._retry_all_failures = Mock(side_effect=RuntimeError("late"))

    assert automator.run_automation() is False
    out = capsys.readouterr().out
    assert "RUN STOPPED EARLY" in out and "late" in out
    assert SUCCESS not in out


def test_clean_run_returns_true(automator, song_dir):
    write_track(song_dir / "Bass.mp3")
    _stub_run(automator, [SONG])
    automator._process_single_song = lambda song: automator._register_song_tracks(song, [BASS])

    assert automator.run_automation() is True


# --- Task 4: the retry queue keeps an entry until its retry succeeds ---------


def _entry(track, attempt, song=SONG):
    return {"song": song, "track": track, "attempt": attempt, "reason": "Download failed"}


def test_tier1_retry_that_raises_keeps_the_entry(automator):
    entry = _entry(BASS, 1)
    automator.failed_downloads.append(entry)
    automator._attempt_track_download = Mock(side_effect=RuntimeError("boom"))

    with pytest.raises(RuntimeError):
        automator._retry_song_failures(SONG)

    assert entry in automator.failed_downloads


def test_tier2_retry_that_raises_moves_on(automator):
    first, second = _entry(DRUMS, 2), _entry(BASS, 2)
    automator.failed_downloads += [first, second]
    automator._attempt_track_download = Mock(side_effect=[RuntimeError("x"), True])

    automator._retry_all_failures()

    assert automator.failed_downloads == [first]
    assert first["attempt"] == 3
    assert "x" in automator._track_reasons[(SONG["url"], DRUMS["index"])]


@pytest.mark.parametrize("stopper", [InvalidSessionIdException("gone"), BotChallengeError("bot")])
def test_tier2_stops_on_a_run_stopper(automator, stopper):
    first, second = _entry(DRUMS, 2), _entry(BASS, 2)
    automator.failed_downloads += [first, second]
    automator._attempt_track_download = Mock(side_effect=stopper)

    automator._retry_all_failures()

    assert automator._attempt_track_download.call_count == 1
    assert automator._run_stopped is True
    assert automator._track_reasons[(SONG["url"], DRUMS["index"])].startswith("retry stopped (")
    assert automator._track_reasons[(SONG["url"], BASS["index"])].startswith("not retried (")


def test_failed_retry_notes_reason(automator):
    entry = _entry(BASS, 1)
    automator.failed_downloads.append(entry)
    automator._attempt_track_download = Mock(return_value=False)

    automator._retry_song_failures(SONG)

    assert entry["attempt"] == 2
    assert automator._track_reasons[(SONG["url"], BASS["index"])] == "browser retry failed"


@pytest.mark.parametrize("tier, attempt", [("_retry_song_failures", 1), ("_retry_all_failures", 2)])
def test_successful_retry_removes_entry(automator, tier, attempt):
    automator.failed_downloads.append(_entry(BASS, attempt))
    automator._attempt_track_download = Mock(return_value=True)

    if tier == "_retry_song_failures":
        automator._retry_song_failures(SONG)
    else:
        automator._retry_all_failures()

    assert automator.failed_downloads == []


# --- Task 5: exit code and Ctrl-C --------------------------------------------


def test_interrupt_handler_raises_keyboard_interrupt():
    import karaoke_automator as ka

    with pytest.raises(KeyboardInterrupt):
        ka._interrupt_handler(15, None)


def test_ignore_signals_sets_sig_ign():
    import signal


    with patch("karaoke_automator.signal.signal") as set_handler:
        _REAL_IGNORE_SIGNALS()

    set_handler.assert_any_call(signal.SIGINT, signal.SIG_IGN)
    set_handler.assert_any_call(signal.SIGTERM, signal.SIG_IGN)


def test_exit_codes():
    from karaoke_automator import exit_code_for

    assert exit_code_for(True, False) == 0
    assert exit_code_for(False, False) == 1
    assert exit_code_for(None, False) == 1
    assert exit_code_for(False, True) == 130


def test_keyboard_interrupt_prints_summary_once_then_propagates(automator):
    _stub_run(automator, [SONG, SONG2])
    automator._process_single_song = Mock(side_effect=KeyboardInterrupt)
    automator._display_failure_summary = Mock(return_value=False)

    with pytest.raises(KeyboardInterrupt):
        automator.run_automation()

    automator._display_failure_summary.assert_called_once()
    automator._generate_final_reports.assert_called_once_with(failed=True)
    assert automator._abort_reason.startswith("interrupted")


# --- Gate 2: the progress display must not wipe the summary -----------------


@pytest.mark.parametrize("error", [RuntimeError("boom"), KeyboardInterrupt()])
def test_progress_display_stops_before_the_summary(automator, error):
    from packages.progress.progress_tracker import ProgressTracker

    _stub_run(automator, [SONG])
    automator.progress = ProgressTracker(show_display=False)

    def process(song):
        automator.progress.start_song(song["name"], [BASS])
        raise error

    automator._process_single_song = process

    try:
        automator.run_automation()
    except KeyboardInterrupt:
        pass

    assert automator.progress._stop_display is True
    assert not automator.progress._display_thread.is_alive()


# --- fix 1's deferred minors (fix 2) -----------------------------------------


def _one_song_failure(automator):
    automator._song_failures.append((SONG, "re-login failed"))


def test_printed_summary_is_not_logged_at_error(automator, caplog):
    import logging

    _one_song_failure(automator)
    with caplog.at_level(logging.INFO):
        automator._display_failure_summary()

    failed_songs = [r for r in caplog.records if "FAILED SONGS" in r.getMessage()]
    assert [r.levelno for r in failed_songs] == [logging.INFO]


def test_unprinted_summary_is_logged_at_error(automator, caplog):
    # Guard: passes before and after.
    import logging

    automator.show_progress = False
    _one_song_failure(automator)
    with caplog.at_level(logging.INFO):
        automator._display_failure_summary()

    failed_songs = [r for r in caplog.records if "FAILED SONGS" in r.getMessage()]
    assert [r.levelno for r in failed_songs] == [logging.ERROR]


def test_interrupt_ignores_signals_before_summary(automator, _keep_pytest_interruptible):
    order = []
    _keep_pytest_interruptible.side_effect = lambda: order.append("ignore")
    _stub_run(automator, [SONG])
    automator._process_single_song = Mock(side_effect=KeyboardInterrupt)
    automator._display_failure_summary = Mock(
        side_effect=lambda: order.append("summary") or False)

    with pytest.raises(KeyboardInterrupt):
        automator.run_automation()

    assert order == ["ignore", "summary"]


def test_interrupt_before_first_song_says_so(automator):
    _stub_run(automator, [SONG])
    automator.load_songs_config = Mock(side_effect=KeyboardInterrupt)
    automator._display_failure_summary = Mock(return_value=False)

    with pytest.raises(KeyboardInterrupt):
        automator.run_automation()

    assert "before any song's tracks were listed" in automator._abort_reason


# --- Set-aside files are listed (docs/known-issues.md, "Direct-API safety limits")


def test_clean_summary_lists_files_set_aside_this_run(automator, song_dir, capsys):
    clear_set_aside_record()
    junk = song_dir / "Bass.mp3.part"
    junk.write_bytes(b"partial")
    moved = set_aside(junk)

    assert automator._display_failure_summary() is True
    out = capsys.readouterr().out
    assert f"✅ {SUCCESS}!" in out
    assert "SET ASIDE (1)" in out
    assert str(moved) in out
    clear_set_aside_record()


def test_unclean_summary_lists_files_set_aside_this_run(automator, song_dir, capsys):
    clear_set_aside_record()
    junk = song_dir / "Bass.mp3"
    junk.write_bytes(b"<html>")
    moved = set_aside(junk)
    automator._abort_reason = "interrupted"

    assert automator._display_failure_summary() is False
    out = capsys.readouterr().out
    assert "SET ASIDE (1)" in out and str(moved) in out
    clear_set_aside_record()


def test_no_set_aside_block_when_nothing_was_set_aside(automator, capsys):
    clear_set_aside_record()

    automator._display_failure_summary()

    assert "SET ASIDE" not in capsys.readouterr().out


def test_set_aside_list_reaches_the_console_without_progress_display(
        automator, song_dir, caplog):
    clear_set_aside_record()
    junk = song_dir / "Bass.mp3.part"
    junk.write_bytes(b"partial")
    moved = set_aside(junk)
    automator.show_progress = False

    with caplog.at_level(logging.INFO):
        assert automator._display_failure_summary() is True

    listed = [r for r in caplog.records if str(moved) in r.getMessage()]
    assert listed and all(r.levelno == logging.WARNING for r in listed)
    clear_set_aside_record()


def test_run_automation_forgets_set_asides_of_an_earlier_run(automator, tmp_path):
    clear_set_aside_record()
    old = tmp_path / "old.mp3"
    old.write_bytes(b"x")
    set_aside(old)
    automator._setup_automation_session = Mock(return_value=False)

    automator.run_automation()

    assert set_aside_this_run() == []
