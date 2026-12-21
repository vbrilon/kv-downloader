"""A song requested at a non-zero key is a separate download, in its own folder.

Decision "Phase 3 outcome" item 2 (2026-12-19) and fix 4's folder suffix
(docs/decisions.md, "2026-12-20: mixer state after reload"): before fix 4 a
key change was "already downloaded" because the old key's <track>.mp3
existed (finding F12). Stats keep the song's name whatever the folder.
"""

from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from packages.download_management.download_manager import DownloadManager
from packages.track_management.track_manager import MixerState
from tests.automator_helpers import BASS, make_automator, write_track

URL = "https://example.com/tush"
SONG2 = {"name": "Tush", "url": URL, "key": 2}


@pytest.fixture
def library(tmp_path, monkeypatch):
    import packages.configuration.config as cfg

    monkeypatch.setattr(cfg, "DOWNLOAD_FOLDER", str(tmp_path))
    return tmp_path


def test_key_zero_folder_is_song_name():
    assert make_automator()._song_folder_name({"name": "Tush", "url": URL, "key": 0}) == "Tush"


def test_key_suffix():
    a = make_automator()
    assert a._song_folder_name(SONG2) == "Tush (+2)"
    assert a._song_folder_name({"name": "Tush", "url": URL, "key": -3}) == "Tush (-3)"


def test_key0_track_does_not_count_for_key2_song(library):
    a = make_automator()
    (library / "Tush").mkdir()
    write_track(library / "Tush" / "Bass.mp3")
    assert a._track_file_already_exists(SONG2, "Bass") is False
    (library / "Tush (+2)").mkdir()
    write_track(library / "Tush (+2)" / "Bass.mp3")
    assert a._track_file_already_exists(SONG2, "Bass") is True


def test_browser_download_uses_key_folder_and_song_name(library):
    a = make_automator()
    a.track_manager.read_mixer_state.return_value = MixerState("1", 2, True)
    a.track_manager.solo_track.return_value = True
    a.download_manager.download_current_mix.return_value = True
    a._download_single_track(SONG2, BASS, 2)
    kwargs = a.download_manager.download_current_mix.call_args.kwargs
    assert kwargs["song_folder"] == "Tush (+2)"
    assert kwargs["song_name"] == "Tush"


def _download_manager():
    return DownloadManager(
        driver=Mock(),
        wait=Mock(),
        progress_tracker=Mock(),
        file_manager=MagicMock(),
        chrome_manager=Mock(),
        stats_reporter=Mock(),
    )


def test_download_manager_stats_use_song_name():
    dm = _download_manager()
    _, song_name, _ = dm._setup_download_context(URL, "Bass", "Tush (+2)", 1, song_name="Tush")
    assert song_name == "Tush"
    context = dm._initialize_monitoring_context(Path("/x/Tush (+2)"), "Bass", song_name="Tush")
    assert context["song_name"] == "Tush"


def test_setup_download_context_without_progress_tracker():
    """The automator passes progress_tracker=None when the progress display
    is off; setting up a track's download must still work."""
    dm = _download_manager()
    dm.progress_tracker = None
    _, song_name, track_index = dm._setup_download_context(URL, "Bass", "Tush", 1)
    assert (song_name, track_index) == ("Tush", 1)


def test_download_manager_stats_fall_back_to_folder():
    dm = _download_manager()
    _, song_name, _ = dm._setup_download_context(URL, "Bass", "Tush", 1)
    assert song_name == "Tush"
    context = dm._initialize_monitoring_context(Path("/x/Tush"), "Bass")
    assert context["song_name"] == "Tush"


def test_monitor_thread_gets_song_name():
    dm = _download_manager()
    with patch("packages.download_management.download_manager.threading.Thread") as thread:
        dm.start_completion_monitoring(Path("/x/Tush (+2)"), "Bass", 1, song_name="Tush")
    args = thread.call_args.kwargs["args"]
    assert "Tush" in args
