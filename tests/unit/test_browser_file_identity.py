"""Browser-path file identity (Phase 4 step 1, F8/F15/F29).

A browser download is saved under a track's name only when it is new since
the pre-click snapshot, its site filename names that track at the song's
key, and it is a usable MP3. Plan:
docs/plans/2026-12-20-phase4-step1-browser-correctness.md.
"""

import logging
import os
import time
from unittest.mock import MagicMock, Mock, patch

import pytest

from packages.di.adapters import FileManagerAdapter
from packages.download_management.download_manager import (
    DownloadManager,
    classify_download,
)
from packages.file_operations.file_manager import FileManager

SONG = "Creedence_Clearwater_Revival_Fortunate_Son"
TRACK_BYTES = 300 * 1024  # above MIN_TRACK_BYTES (256 KiB)


def raw(label, key="", dup=""):
    return f"{SONG}({label}_Custom_Backing_Track{key}){dup}.mp3"


def write_mp3(path, size=TRACK_BYTES, head=b"ID3"):
    path.write_bytes(head + b"\0" * (size - len(head)))
    return path


def make_dm():
    dm = DownloadManager(
        driver=Mock(), wait=Mock(), progress_tracker=Mock(),
        file_manager=FileManagerAdapter(FileManager()),
        chrome_manager=Mock(), stats_reporter=Mock(),
    )
    dm._wait_for_download_readiness = Mock(return_value=True)
    dm._check_and_handle_inline_popups = Mock()
    dm._handle_timeout = Mock()
    return dm


def run_monitor(dm, folder, track, names, key=0, initial=(), events=()):
    """Run the completion monitor on `folder`. `events` are callables run
    one per poll interval (the next file event of the test)."""
    pending = list(events)

    def tick(_interval):
        if pending:
            pending.pop(0)()

    dm._wait_for_check_interval = Mock(side_effect=tick)
    ctx = dm._initialize_monitoring_context(
        folder, track, song_name="Song",
        initial_files=set(initial),
        gate={"names": list(names), "expected_key": key},
    )
    result = {"success": False}
    dm._monitor_download_progress(ctx, 1, result)
    return result


def failures(dm):
    return [c for c in dm.stats_reporter.record_track_completion.call_args_list
            if c.kwargs.get("success") is False]


# --- classify_download: the gate's table -------------------------------

@pytest.mark.parametrize("fname, track, names, key, expected", [
    ("mystery.mp3", "Drum Kit", ["Bass", "Drum Kit"], 0, "unidentified"),
    (raw("Kazoo"), "Drum Kit", ["Bass", "Drum Kit"], 0, "unidentified"),
    (raw("Bass"), "Bass", ["Bass", "Bass"], 0, "unidentified"),
    (raw("Bass"), "Drum Kit", ["Bass", "Drum Kit"], 0, "other"),
    (raw("Drum_Kit", "+2"), "Drum Kit", ["Bass", "Drum Kit"], 0, "unidentified"),
    (raw("Drum_Kit", "+2"), "Drum Kit", ["Bass", "Drum Kit"], 2, "match"),
    (raw("Drum_Kit"), "Drum Kit", ["Bass", "Drum Kit"], 0, "match"),
    (raw("Drum_Kit", dup=" (1)"), "Drum Kit", ["Bass", "Drum Kit"], 0, "match"),
])
def test_classify_download_table(fname, track, names, key, expected):
    assert classify_download(fname, track, names, key)[0] == expected


def test_classify_detail_names_the_key():
    cls, detail = classify_download(raw("Drum_Kit", "+2"), "Drum Kit", ["Drum Kit"], 0)
    assert cls == "unidentified"
    assert "key suffix +2, expected +0" in detail


def test_fallback_without_names_is_exact_only(caplog):
    with caplog.at_level(logging.WARNING):
        cls, _ = classify_download(raw("Bass"), "Synth Bass", None, 0)
    assert cls == "unidentified"
    assert "no song track list" in caplog.text


# --- the monitor ------------------------------------------------------

def test_accepts_file_labelled_as_current_track(tmp_path):
    dm = make_dm()
    write_mp3(tmp_path / raw("Drum_Kit"))
    result = run_monitor(dm, tmp_path, "Drum Kit", ["Bass", "Drum Kit"])
    assert result["success"] is True
    assert (tmp_path / "Drum Kit.mp3").exists()


def test_click_label_matches_intro_count_click(tmp_path):
    dm = make_dm()
    write_mp3(tmp_path / raw("Click"))
    result = run_monitor(dm, tmp_path, "Intro count Click", ["Intro count Click", "Bass"])
    assert result["success"] is True
    assert (tmp_path / "Intro count Click.mp3").exists()


def test_sanitized_track_name_is_found(tmp_path):
    dm = make_dm()
    write_mp3(tmp_path / raw("Bass_Synth"))
    result = run_monitor(dm, tmp_path, "Bass _ Synth", ["Bass _ Synth", "Drum Kit"])
    assert result["success"] is True


def test_other_track_file_left_in_place(tmp_path, caplog):
    dm = make_dm()
    bass = write_mp3(tmp_path / raw("Bass"))
    with caplog.at_level(logging.WARNING):
        result = run_monitor(
            dm, tmp_path, "Drum Kit", ["Bass", "Drum Kit"],
            events=[lambda: None, lambda: write_mp3(tmp_path / raw("Drum_Kit"))],
        )
    assert result["success"] is True
    assert bass.exists()
    assert (tmp_path / "Drum Kit.mp3").exists()
    warned = [r for r in caplog.records if "leaving it in place" in r.getMessage()]
    assert len(warned) == 1
    assert "'Bass'" in warned[0].getMessage() and "'Drum Kit'" in warned[0].getMessage()


@pytest.mark.parametrize("fname, names", [
    ("mystery.mp3", ["Bass", "Drum Kit"]),
    (raw("Bass"), ["Bass", "Bass"]),
    (raw("Kazoo"), ["Bass", "Drum Kit"]),
])
def test_unidentified_file_fails_track(tmp_path, fname, names):
    dm = make_dm()
    f = write_mp3(tmp_path / fname)
    track = names[0]
    result = run_monitor(dm, tmp_path, track, names)
    assert result["success"] is False
    assert f.exists()
    assert not (tmp_path / f"{track}.mp3").exists()
    fails = failures(dm)
    assert len(fails) == 1
    assert fails[0].kwargs["error_message"] == "Unidentified download file"
    dm._handle_timeout.assert_not_called()


def test_wrong_key_suffix_fails_track(tmp_path, caplog):
    dm = make_dm()
    write_mp3(tmp_path / raw("Drum_Kit", "+2"))
    with caplog.at_level(logging.ERROR):
        result = run_monitor(dm, tmp_path, "Drum Kit", ["Drum Kit"], key=0)
    assert result["success"] is False
    assert "key suffix +2, expected +0" in caplog.text

    dm2 = make_dm()
    result2 = run_monitor(dm2, tmp_path, "Drum Kit", ["Drum Kit"], key=2)
    assert result2["success"] is True


def test_files_present_before_click_are_ignored(tmp_path, caplog):
    dm = make_dm()
    before = [write_mp3(tmp_path / n) for n in
              ("mystery.mp3", raw("Bass"), raw("Drum_Kit"))]
    with caplog.at_level(logging.WARNING):
        result = run_monitor(
            dm, tmp_path, "Drum Kit", ["Bass", "Drum Kit"],
            initial=[p.name for p in before],
            events=[lambda: write_mp3(tmp_path / raw("Drum_Kit", dup=" (1)"))],
        )
    assert result["success"] is True
    assert all(p.exists() for p in before)
    assert (tmp_path / "Drum Kit.mp3").exists()
    assert "leaving it in place" not in caplog.text
    assert failures(dm) == []


def test_match_wins_over_unidentified_in_same_poll(tmp_path, caplog):
    dm = make_dm()
    write_mp3(tmp_path / raw("Drum_Kit"))
    mystery = write_mp3(tmp_path / "mystery.mp3")
    with caplog.at_level(logging.ERROR):
        result = run_monitor(dm, tmp_path, "Drum Kit", ["Bass", "Drum Kit"])
    assert result["success"] is True
    assert mystery.exists()
    errors = [r for r in caplog.records
              if r.levelno == logging.ERROR and "mystery.mp3" in r.getMessage()]
    assert len(errors) == 1


def test_duplicate_candidates_newest_wins(tmp_path, caplog):
    dm = make_dm()
    older = write_mp3(tmp_path / raw("Drum_Kit"))
    newer = write_mp3(tmp_path / raw("Drum_Kit", dup=" (1)"), head=b"ID3new")
    past = time.time() - 30
    os.utime(older, (past, past))
    with caplog.at_level(logging.WARNING):
        result = run_monitor(dm, tmp_path, "Drum Kit", ["Drum Kit"])
    assert result["success"] is True
    assert older.exists()
    assert not newer.exists()
    assert (tmp_path / "Drum Kit.mp3").read_bytes().startswith(b"ID3new")
    assert sum("leaving it in place" in r.getMessage() for r in caplog.records) == 1


def test_snapshot_sees_rename_made_just_before(tmp_path):
    dm = make_dm()
    f = write_mp3(tmp_path / raw("Drum_Kit"))
    dm.file_manager._scan_directory_cached(tmp_path)  # warm the 2 s cache
    f.rename(tmp_path / "Drum Kit.mp3")
    snap = dm._get_initial_file_snapshot(tmp_path)
    assert "Drum Kit.mp3" in snap
    assert raw("Drum_Kit") not in snap


def test_snapshot_taken_before_click(tmp_path):
    dm = make_dm()
    dm.file_manager = MagicMock(wraps=dm.file_manager)
    dm.file_manager.setup_song_folder.return_value = tmp_path
    dm._navigate_and_find_download_button = Mock(return_value=Mock())
    dm._validate_pre_download_requirements = Mock(return_value=True)
    dm._execute_download_action = Mock(
        side_effect=lambda *a, **k: write_mp3(tmp_path / raw("Drum_Kit")))
    dm.file_manager.wait_for_download_to_start = Mock(return_value=True)
    captured = {}

    def fake_start(*args, **kwargs):
        captured.update(kwargs)
        t = Mock()
        t.join = Mock()
        return t

    dm.start_completion_monitoring = fake_start
    dm.download_current_mix("https://x/song.html", "Drum Kit", song_folder="Song",
                            track_index=1, song_name="Song",
                            song_track_names=["Drum Kit"])
    assert raw("Drum_Kit") not in captured["initial_files"]
    assert captured["gate"] == {"names": ["Drum Kit"], "expected_key": 0}


# --- the automator passes the song's sanitized track names --------------

def test_automator_passes_song_track_names(tmp_path):
    from tests.automator_helpers import make_automator

    a = make_automator()
    a.download_manager.sanitize_filesystem_name.side_effect = lambda n: n.replace("/", "_")
    song = {"name": "Song", "url": "https://x/song.html", "key": 0}
    tracks = [{"name": "Bass / Synth", "index": "0"}, {"name": "Drum Kit", "index": "1"}]
    a._song_tracks = [(song, tracks)]
    a.download_manager.download_current_mix.return_value = True
    a.solo_track = Mock(return_value=True)
    with patch("packages.configuration.config.DOWNLOAD_FOLDER", str(tmp_path)), \
         patch("packages.configuration.DOWNLOAD_FOLDER", str(tmp_path)):
        a._download_single_track(song, tracks[1], 0)
    kwargs = a.download_manager.download_current_mix.call_args.kwargs
    assert kwargs["song_track_names"] == ["Bass _ Synth", "Drum Kit"]


# --- Task 3: an unusable or unrenamed file fails the track (F15, F29) ----

@pytest.mark.parametrize("make_file, reason", [
    (lambda p: write_mp3(p, size=100 * 1024), "not a usable MP3"),
    (lambda p: write_mp3(p, head=b"<html>"), "not a usable MP3"),
])
def test_unusable_file_fails_track(tmp_path, caplog, make_file, reason):
    dm = make_dm()
    make_file(tmp_path / raw("Drum_Kit"))
    with caplog.at_level(logging.ERROR):
        result = run_monitor(dm, tmp_path, "Drum Kit", ["Drum Kit"])
    assert result["success"] is False
    assert reason in caplog.text
    fails = failures(dm)
    assert len(fails) == 1
    assert fails[0].kwargs["error_message"] == "Downloaded file unusable"
    dm._handle_timeout.assert_not_called()
    assert not any(c.kwargs.get("success") is True
                   for c in dm.stats_reporter.record_track_completion.call_args_list)


def test_rename_target_exists_fails_track(tmp_path, caplog):
    dm = make_dm()
    existing = write_mp3(tmp_path / "Drum Kit.mp3", head=b"ID3old")
    new = write_mp3(tmp_path / raw("Drum_Kit"))
    with caplog.at_level(logging.ERROR):
        result = run_monitor(dm, tmp_path, "Drum Kit", ["Drum Kit"],
                             initial=["Drum Kit.mp3"])
    assert result["success"] is False
    assert "not renamed" in caplog.text
    assert new.exists()
    assert existing.read_bytes().startswith(b"ID3old")
    fails = failures(dm)
    assert len(fails) == 1
    assert fails[0].kwargs["error_message"] == "Downloaded file unusable"
    dm._handle_timeout.assert_not_called()


# --- gate 2 I1: no song track list → exact name only, end to end ---------

def test_monitor_without_track_list_is_exact_only(tmp_path):
    dm = make_dm()
    ctx = dm._initialize_monitoring_context(tmp_path, "Synth Bass", song_name="Song",
                                            initial_files=set())
    write_mp3(tmp_path / raw("Bass"))
    dm._wait_for_check_interval = Mock()
    result = {"success": False}
    dm._monitor_download_progress(ctx, 1, result)
    assert result["success"] is False
    assert not (tmp_path / "Synth Bass.mp3").exists()


def test_download_current_mix_without_track_list_passes_empty_names(tmp_path):
    dm = make_dm()
    dm.file_manager = MagicMock(wraps=dm.file_manager)
    dm.file_manager.setup_song_folder.return_value = tmp_path
    dm._navigate_and_find_download_button = Mock(return_value=Mock())
    dm._validate_pre_download_requirements = Mock(return_value=True)
    dm._execute_download_action = Mock()
    dm.file_manager.wait_for_download_to_start = Mock(return_value=True)
    captured = {}

    def fake_start(*args, **kwargs):
        captured.update(kwargs)
        return Mock()

    dm.start_completion_monitoring = fake_start
    dm.download_current_mix("https://x/song.html", "Synth Bass", song_folder="Song",
                            track_index=1, song_name="Song")
    assert captured["gate"]["names"] == []
