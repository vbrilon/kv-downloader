"""A track counted as downloaded must have its final <track>.mp3 on disk.

On 2026-12-19, 5 of 58 tracks reported complete were left as full-size
.part/.crdownload files with no .mp3 (renamed back after the download
finished). See
docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md.

Only tracks counted as downloaded are checked: a direct-API failure has
no file by design and is deliberately not retried via the browser path.
"""

from unittest.mock import MagicMock, Mock

import pytest

from packages.download_management.direct_api.direct_downloader import MP3FetchError
from tests.automator_helpers import BASS, DRUMS, SONG, make_automator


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


def _queued(a, attempt):
    return [f["track"]["name"] for f in a.failed_downloads if f["attempt"] == attempt]


def _mark(a, *tracks):
    for t in tracks:
        a._mark_downloaded(SONG, t)


# --- per song: queue a missing file for the Tier 1 retry -------------------


def test_downloaded_track_without_mp3_is_queued_for_retry(automator, song_dir):
    _mark(automator, DRUMS, BASS)
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
    (song_dir / "Bass.mp3.part").write_bytes(b"x")  # finished, renamed back

    automator._queue_missing_track_files(SONG, [DRUMS, BASS])

    assert _queued(automator, 1) == ["Bass"]
    assert automator.failed_downloads[0]["song"] is SONG


def test_track_never_counted_as_downloaded_is_not_queued(automator, song_dir):
    # e.g. a direct-API failure or a cascade-aborted track: no file by design.
    automator._queue_missing_track_files(SONG, [DRUMS, BASS])

    assert automator.failed_downloads == []


def test_track_already_queued_is_not_queued_twice(automator, song_dir):
    _mark(automator, BASS)
    automator._record_failed_download(SONG, BASS, "Download failed")

    automator._queue_missing_track_files(SONG, [BASS])

    assert _queued(automator, 1) == ["Bass"]


def test_only_tracks_within_max_tracks_are_checked(automator, song_dir):
    _mark(automator, DRUMS, BASS)
    automator.max_tracks_per_song = 1

    automator._queue_missing_track_files(SONG, [DRUMS, BASS])

    assert _queued(automator, 1) == ["Drum Kit"]


def test_tracks_are_remembered_for_the_end_of_run_check(automator, song_dir):
    automator._register_song_tracks(SONG, [DRUMS])

    assert automator._song_tracks == [(SONG, [DRUMS])]


def test_check_runs_after_downloads_and_before_tier1_retry(automator):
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

    assert calls.index("_download_all_tracks") < calls.index("_queue_missing_track_files")
    assert calls.index("_queue_missing_track_files") < calls.index("_retry_song_failures")


# --- which outcomes count as downloaded -------------------------------------


def _direct_result():
    return Mock(
        size_bytes=10,
        elapsed_s=1.0,
        basket_s=0.1,
        render_s=0.1,
        transfer_s=0.1,
        server_label="Bass",
        verified=True,
    )


def test_unverified_result_is_logged_unverified(automator, song_dir, caplog):
    import logging

    downloader = Mock()
    result = _direct_result()
    result.verified = False
    downloader.download_track.return_value = result

    with caplog.at_level(logging.INFO):
        automator._download_single_track_direct_api(SONG, BASS, 0, downloader, song_dir)

    assert "UNVERIFIED (hash-only; server label 'Bass')" in caplog.text
    assert "verified 'Bass'" not in caplog.text


def test_direct_api_success_counts_as_downloaded(automator, song_dir):
    downloader = Mock()
    downloader.download_track.return_value = _direct_result()

    assert automator._download_single_track_direct_api(SONG, BASS, 0, downloader, song_dir)
    assert automator._is_downloaded(SONG, BASS)


def test_direct_api_failure_does_not_count_as_downloaded(automator, song_dir):
    downloader = Mock()
    downloader.download_track.side_effect = MP3FetchError("CDN 500")

    assert not automator._download_single_track_direct_api(SONG, BASS, 0, downloader, song_dir)
    assert not automator._is_downloaded(SONG, BASS)


def test_browser_download_success_counts_as_downloaded(automator, song_dir):
    automator.ensure_only_track_active = Mock()
    automator.solo_track = Mock(return_value=True)
    automator.download_manager.download_current_mix.return_value = True

    assert automator._download_single_track(SONG, BASS, 0)
    assert automator._is_downloaded(SONG, BASS)


def test_browser_download_failure_does_not_count_as_downloaded(automator, song_dir):
    automator.ensure_only_track_active = Mock()
    automator.solo_track = Mock(return_value=True)
    automator.download_manager.download_current_mix.return_value = False

    assert not automator._download_single_track(SONG, BASS, 0)
    assert not automator._is_downloaded(SONG, BASS)


def test_retry_success_counts_as_downloaded(automator, song_dir):
    automator.ensure_only_track_active = Mock()
    automator.solo_track = Mock(return_value=True)
    automator.download_manager.download_current_mix.return_value = True

    assert automator._attempt_track_download(SONG, BASS, 0)
    assert automator._is_downloaded(SONG, BASS)


# --- end of run: anything still missing is a permanent failure -------------


def test_still_missing_at_end_of_run_is_a_permanent_failure(automator, song_dir):
    _mark(automator, DRUMS, BASS)
    (song_dir / "Drum Kit.mp3").write_bytes(b"x")
    automator._song_tracks = [(SONG, [DRUMS, BASS])]

    automator._flag_missing_track_files()

    assert [t["name"] for _s, t, _r in automator._final_missing] == ["Bass"]


def test_permanent_failure_is_not_flagged_twice(automator, song_dir):
    _mark(automator, BASS)
    automator._song_tracks = [(SONG, [BASS])]
    automator.failed_downloads.append(
        {"song": SONG, "track": BASS, "attempt": 3, "reason": "Download failed"}
    )

    automator._flag_missing_track_files()

    assert [t["name"] for _s, t, _r in automator._final_missing] == ["Bass"]
    assert _queued(automator, 3) == ["Bass"]


def test_end_of_run_check_runs_before_the_failure_summary(automator):
    calls = []
    automator._setup_automation_session = lambda: True
    automator.load_songs_config = lambda: [SONG]
    automator._process_single_song = lambda song: None
    automator.file_manager = MagicMock()
    automator._generate_final_reports = lambda *a, **k: None
    automator._flag_missing_track_files = lambda: calls.append("flag")
    automator._display_failure_summary = lambda: calls.append("summary") or True

    assert automator.run_automation() is True
    assert calls == ["flag", "summary"]


def test_failing_end_of_run_check_does_not_hide_the_summary(automator):
    calls = []
    automator._setup_automation_session = lambda: True
    automator.load_songs_config = lambda: [SONG]

    def crash(song):
        raise RuntimeError("boom")

    automator._process_single_song = crash
    automator._generate_final_reports = lambda *a, **k: None

    def flag():
        calls.append("flag")
        raise OSError("volume gone")  # must not hide the summary

    automator._flag_missing_track_files = flag
    automator._display_failure_summary = lambda: calls.append("summary")

    assert automator.run_automation() is False
    assert calls == ["flag", "summary"]
    assert "volume gone" in automator._flag_error
