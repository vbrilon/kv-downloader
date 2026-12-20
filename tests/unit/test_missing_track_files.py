"""A track counted as downloaded must have its final <track>.mp3 on disk.

On 2026-12-19, 5 of 58 tracks reported complete were left as full-size
.part/.crdownload files with no .mp3 (renamed back after the download
finished). See
docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md.
"""

from unittest.mock import MagicMock

import pytest

from karaoke_automator import KaraokeVersionAutomator

SONG = {"name": "Test Song", "url": "https://example.com/test-song", "key": 0}
DRUMS = {"name": "Drum Kit", "index": 1}
BASS = {"name": "Bass", "index": 2}
GUITAR = {"name": "Lead Electric Guitar", "index": 3}


@pytest.fixture
def song_dir(tmp_path, monkeypatch):
    import packages.configuration.config as cfg

    monkeypatch.setattr(cfg, "DOWNLOAD_FOLDER", str(tmp_path))
    folder = tmp_path / SONG["name"]
    folder.mkdir()
    return folder


@pytest.fixture
def automator():
    # Full init wants a real driver; build only what these methods use.
    a = KaraokeVersionAutomator.__new__(KaraokeVersionAutomator)
    a.download_manager = MagicMock()
    a.download_manager.sanitize_filesystem_name.side_effect = lambda n: n
    a.failed_downloads = []
    a.max_tracks_per_song = None
    a._song_tracks = []
    return a


def _queued(a, attempt):
    return [f["track"]["name"] for f in a.failed_downloads if f["attempt"] == attempt]


# --- per song: queue a missing file for the Tier 1 retry -------------------


def test_missing_mp3_is_queued_for_retry(automator, song_dir):
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
    (song_dir / "Bass.mp3.part").write_bytes(b"x")  # finished, renamed back

    automator._queue_missing_track_files(SONG, [DRUMS, BASS])

    assert _queued(automator, 1) == ["Bass"]
    assert automator.failed_downloads[0]["song"] is SONG


def test_track_already_queued_is_not_queued_twice(automator, song_dir):
    automator._record_failed_download(SONG, BASS, "Download failed")

    automator._queue_missing_track_files(SONG, [BASS])

    assert _queued(automator, 1) == ["Bass"]


def test_only_tracks_within_max_tracks_are_checked(automator, song_dir):
    automator.max_tracks_per_song = 1

    automator._queue_missing_track_files(SONG, [DRUMS, BASS])

    assert _queued(automator, 1) == ["Drum Kit"]


def test_tracks_are_remembered_for_the_end_of_run_check(automator, song_dir):
    automator._queue_missing_track_files(SONG, [DRUMS])

    assert automator._song_tracks == [(SONG, [DRUMS])]


def test_check_runs_after_downloads_and_before_tier1_retry(automator):
    calls = []
    for step in (
        "_start_song_tracking",
        "_setup_mixer_controls",
        "_prepare_song_folder",
        "_download_all_tracks",
        "_queue_missing_track_files",
        "_retry_song_failures",
        "_finish_song_processing",
    ):
        setattr(automator, step, lambda *a, _s=step: calls.append(_s))

    automator._process_song_with_tracks(SONG, [DRUMS], 0)

    assert calls.index("_download_all_tracks") < calls.index("_queue_missing_track_files")
    assert calls.index("_queue_missing_track_files") < calls.index("_retry_song_failures")


# --- end of run: anything still missing is a permanent failure -------------


def test_still_missing_at_end_of_run_is_a_permanent_failure(automator, song_dir):
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
    automator._song_tracks = [(SONG, [DRUMS, BASS])]

    automator._flag_missing_track_files()

    assert _queued(automator, 3) == ["Bass"]


def test_permanent_failure_is_not_flagged_twice(automator, song_dir):
    automator._song_tracks = [(SONG, [BASS])]
    automator.failed_downloads.append(
        {"song": SONG, "track": BASS, "attempt": 3, "reason": "Download failed"}
    )

    automator._flag_missing_track_files()

    assert _queued(automator, 3) == ["Bass"]


def test_end_of_run_check_runs_before_the_failure_summary(automator):
    calls = []
    automator._setup_automation_session = lambda: True
    automator.load_songs_config = lambda: [SONG]
    automator._process_single_song = lambda song: None
    automator.file_manager = MagicMock()
    automator._generate_final_reports = lambda *a, **k: None
    automator._flag_missing_track_files = lambda: calls.append("flag")
    automator._display_failure_summary = lambda: calls.append("summary")

    assert automator.run_automation() is True
    assert calls == ["flag", "summary"]
