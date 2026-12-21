"""End of run: `.leftover` files in a song folder whose every track has a
usable .mp3 are deleted; the rest are kept and listed (docs/decisions.md,
"2026-12-21: delete leftovers once the song is complete")."""

import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from packages.utils.track_files import find_leftovers
from tests.automator_helpers import BASS, DRUMS, SONG, make_automator, write_track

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


def _leftover(folder, name="Bass.mp3.part.leftover", data=b"partial"):
    path = folder / name
    path.write_bytes(data)
    return path


# --- find_leftovers -----------------------------------------------------------


def test_find_leftovers_matches_set_aside_names_only(tmp_path):
    for name in ("Bass.mp3.leftover", "Bass.mp3.part.leftover.3",
                 "x(Organ_1_Custom_Backing_Track).mp3.crdownload.leftover",
                 "Bass.mp3", "leftover.mp3", "Bass.leftover.mp3", "Bass.mp3.leftover.x"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "dir.leftover").mkdir()

    found = sorted(p.name for p in find_leftovers(tmp_path))

    assert found == ["Bass.mp3.leftover", "Bass.mp3.part.leftover.3",
                     "x(Organ_1_Custom_Backing_Track).mp3.crdownload.leftover"]


def test_find_leftovers_of_a_missing_folder_is_empty(tmp_path):
    assert find_leftovers(tmp_path / "nope") == []


# --- the cleanup rule ---------------------------------------------------------


def test_complete_song_folder_loses_its_leftovers(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    new = _leftover(song_dir)
    old = _leftover(song_dir, "x(Drum_Kit_Custom_Backing_Track).mp3.crdownload.leftover.1")
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert not new.exists() and not old.exists()
    assert (song_dir / "Bass.mp3").exists() and (song_dir / "Drum Kit.mp3").exists()
    assert sorted(automator._leftovers_deleted) == sorted([new, old])
    assert automator._leftovers_kept == []


def test_incomplete_song_folder_keeps_its_leftovers(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert left.exists()
    assert automator._leftovers_deleted == []
    assert [p for p, _ in automator._leftovers_kept] == [left]
    assert "not every track" in automator._leftovers_kept[0][1]


def test_junk_mp3_does_not_count_as_complete(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    (song_dir / "Bass.mp3").write_bytes(b"<html>")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert left.exists()


def test_completeness_uses_every_track_not_the_max_tracks_limit(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    left = _leftover(song_dir)
    automator.max_tracks_per_song = 1
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert left.exists()


def test_keep_leftovers_keeps_them_in_a_complete_folder(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    left = _leftover(song_dir)
    automator.keep_leftovers = True
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert left.exists()
    assert automator._leftovers_kept == [(left, "--keep-leftovers")]


def test_song_folder_listed_twice_is_cleaned_once(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])
    automator._register_song_tracks(dict(SONG), [DRUMS, BASS])

    automator._clean_up_leftovers()

    assert automator._leftovers_deleted == [left]
    assert automator._leftovers_kept == []


def test_a_failed_delete_is_kept_with_its_error(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    with patch("pathlib.Path.unlink", side_effect=PermissionError("denied")):
        automator._clean_up_leftovers()

    assert left.exists()
    assert automator._leftovers_kept == [(left, "delete failed: denied")]


def test_an_unreadable_track_keeps_the_folder(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])

    with patch("karaoke_automator.is_usable_track", side_effect=PermissionError("no")):
        automator._clean_up_leftovers()

    assert left.exists()
    assert automator._leftovers_kept[0][0] == left


# --- the summary and the end of the run --------------------------------------


def test_summary_lists_deleted_and_kept_and_stays_clean(automator, capsys):
    deleted = [Path("/lib/A/Bass.mp3.leftover")]
    kept = [(Path("/lib/B/Drum Kit.mp3.part.leftover"),
             "not every track of the song has a usable .mp3")]
    automator._leftovers_deleted = deleted
    automator._leftovers_kept = kept

    assert automator._display_failure_summary() is True
    out = capsys.readouterr().out
    assert f"✅ {SUCCESS}!" in out
    assert "DELETED 1 LEFTOVER" in out and "/lib/A/Bass.mp3.leftover" in out
    assert "LEFTOVERS KEPT (1)" in out
    assert "/lib/B/Drum Kit.mp3.part.leftover" in out and "not every track" in out


def test_no_leftover_lines_when_there_are_none(automator, capsys):
    automator._display_failure_summary()

    out = capsys.readouterr().out
    assert "LEFTOVER" not in out


def test_kept_leftovers_reach_the_console_without_progress_display(automator, caplog):
    automator.show_progress = False
    automator._leftovers_kept = [(Path("/lib/B/x.leftover"), "why")]

    with caplog.at_level(logging.INFO):
        automator._display_failure_summary()

    listed = [r for r in caplog.records if "/lib/B/x.leftover" in r.getMessage()]
    assert listed and all(r.levelno == logging.WARNING for r in listed)


def test_finish_run_cleans_up_after_the_missing_check(automator, song_dir):
    calls = []
    automator._flag_missing_track_files = lambda: calls.append("flag")
    automator._clean_up_leftovers = lambda: calls.append("clean")
    automator._display_failure_summary = lambda: calls.append("summary") or True
    automator._generate_final_reports = lambda failed: None

    automator._finish_run(failed=False)

    assert calls == ["flag", "clean", "summary"]


def test_a_cleanup_error_does_not_stop_the_summary(automator, song_dir, capsys):
    def boom():
        raise RuntimeError("scan failed")

    automator._clean_up_leftovers = boom
    automator._generate_final_reports = lambda failed: None

    assert automator._finish_run(failed=False) is True
    assert SUCCESS in capsys.readouterr().out


# --- review fixes -------------------------------------------------------------


def test_two_songs_sharing_a_folder_must_both_be_complete(automator, song_dir):
    write_track(song_dir / "Drum Kit.mp3")
    left = _leftover(song_dir)
    other = {"name": SONG["name"], "url": "https://example.com/other", "key": 0}
    automator._register_song_tracks(SONG, [DRUMS])
    automator._register_song_tracks(other, [BASS])

    automator._clean_up_leftovers()

    assert left.exists()
    assert [p for p, _ in automator._leftovers_kept] == [left]


def test_a_folder_that_cannot_be_listed_is_reported_and_the_rest_still_run(
        automator, song_dir, tmp_path):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    second = {"name": "Second", "url": "https://example.com/second", "key": 0}
    second_dir = tmp_path / "Second"
    second_dir.mkdir()
    write_track(second_dir / "Bass.mp3")
    left = _leftover(second_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])
    automator._register_song_tracks(second, [BASS])

    real = find_leftovers

    def refuse_first(folder):
        if folder == song_dir:
            raise PermissionError("not permitted")
        return real(folder)

    with patch("karaoke_automator.find_leftovers", side_effect=refuse_first):
        automator._clean_up_leftovers()

    assert automator._leftovers_kept == [(song_dir, "could not check: not permitted")]
    assert automator._leftovers_deleted == [left]


def test_deleted_list_is_info_without_progress_display(automator, caplog):
    automator.show_progress = False
    automator._leftovers_deleted = [Path("/lib/A/x.leftover")]

    with caplog.at_level(logging.INFO):
        automator._display_failure_summary()

    listed = [r for r in caplog.records if "/lib/A/x.leftover" in r.getMessage()]
    assert listed and all(r.levelno == logging.INFO for r in listed)


def test_finish_run_deletes_a_complete_songs_leftover_end_to_end(automator, song_dir, capsys):
    write_track(song_dir / "Drum Kit.mp3")
    write_track(song_dir / "Bass.mp3")
    left = _leftover(song_dir)
    automator._register_song_tracks(SONG, [DRUMS, BASS])
    automator._generate_final_reports = lambda failed: None

    assert automator._finish_run(failed=False) is True

    assert not left.exists()
    out = capsys.readouterr().out
    assert f"✅ {SUCCESS}!" in out and "DELETED 1 LEFTOVER" in out and str(left) in out
