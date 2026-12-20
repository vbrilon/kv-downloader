"""The end-of-run summary tells the truth: every expected track not on disk
as <track>.mp3, and every song that couldn't be processed, is named, and the
success line prints only when nothing is.

Plan: docs/plans/2026-12-20-honest-reporting.md (findings F1-F4, F13, F24,
F25 in docs/investigations/2026-12-19-codebase-review-findings.md).
"""

from unittest.mock import Mock

import pytest

from packages.download_management.direct_api.direct_downloader import MixGenTimeout
from tests.automator_helpers import BASS, DRUMS, SONG, make_automator

SUCCESS = "All tracks downloaded successfully"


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
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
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
    (song_dir / "Bass.mp3").write_bytes(b"x")
    automator._register_song_tracks(SONG, [BASS])

    automator._record_skip_due_to_cascade_abort(SONG, BASS)
    automator._flag_missing_track_files()

    automator.stats.record_track_completion.assert_called_once_with(
        SONG["name"], "Bass", success=True, file_size=1)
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
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
    (song_dir / "Bass.mp3").write_bytes(b"x")
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._flag_missing_track_files()

    assert automator._display_failure_summary() is True
    assert f"✅ {SUCCESS}!" in capsys.readouterr().out


def test_tracks_beyond_max_tracks_are_not_expected(automator, song_dir):
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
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
