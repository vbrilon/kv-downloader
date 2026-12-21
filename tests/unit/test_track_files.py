"""A track file counts as present only when it is a usable MP3, and a junk
one is set aside, never deleted or overwritten.

Plan: docs/plans/2026-12-20-direct-api-safety.md, Task 1 (findings F11, F12).
"""

import logging
from pathlib import Path

import pytest

from packages.utils.track_files import (
    MIN_TRACK_BYTES,
    clear_set_aside_record,
    has_mp3_header,
    is_usable_track,
    set_aside,
    set_aside_this_run,
)


def test_id3_and_frame_sync_are_headers():
    for head in (b"ID3\x04", b"\xff\xfb\x90", b"\xff\xe0\x00"):
        assert has_mp3_header(head), head
    for head in (b"", b"\xff", b"<!D", b"\xff\x1f\x00", b"mp3"):
        assert not has_mp3_header(head), head


def test_real_shaped_track_is_usable(tmp_path):
    track = tmp_path / "Bass.mp3"
    track.write_bytes(b"ID3" + b"\x00" * 3_000_000)
    assert is_usable_track(track) is True


def test_small_file_is_not_usable(tmp_path):
    track = tmp_path / "Bass.mp3"
    track.write_bytes(b"ID3" + b"\x00" * 1000)
    assert is_usable_track(track) is False


def test_junk_header_is_not_usable(tmp_path):
    track = tmp_path / "Bass.mp3"
    track.write_bytes(b"<html>" + b"\x00" * MIN_TRACK_BYTES)
    assert is_usable_track(track) is False


def test_missing_and_directory_are_not_usable(tmp_path):
    assert is_usable_track(tmp_path / "missing.mp3") is False
    folder = tmp_path / "folder.mp3"
    folder.mkdir()
    assert is_usable_track(folder) is False


def test_unreadable_file_raises(tmp_path, monkeypatch):
    track = tmp_path / "Bass.mp3"
    track.write_bytes(b"ID3" + b"\x00" * MIN_TRACK_BYTES)

    def refuse(self, *args, **kwargs):
        raise PermissionError("not permitted")

    monkeypatch.setattr(Path, "open", refuse)
    with pytest.raises(PermissionError):
        is_usable_track(track)


def test_set_aside_renames_and_logs(tmp_path, caplog):
    track = tmp_path / "X.mp3"
    track.write_bytes(b"junk")

    with caplog.at_level(logging.WARNING):
        moved = set_aside(track)

    assert moved == tmp_path / "X.mp3.leftover"
    assert not track.exists()
    assert moved.read_bytes() == b"junk"
    assert "X.mp3" in caplog.text
    assert "X.mp3.leftover" in caplog.text
    assert "4 bytes" in caplog.text


def test_set_aside_never_overwrites(tmp_path):
    (tmp_path / "X.mp3.leftover").write_bytes(b"first")
    (tmp_path / "X.mp3.leftover.1").write_bytes(b"second")
    track = tmp_path / "X.mp3"
    track.write_bytes(b"third")

    moved = set_aside(track)

    assert moved == tmp_path / "X.mp3.leftover.2"
    assert moved.read_bytes() == b"third"
    assert (tmp_path / "X.mp3.leftover").read_bytes() == b"first"
    assert (tmp_path / "X.mp3.leftover.1").read_bytes() == b"second"


def test_set_aside_records_each_new_path_for_the_summary(tmp_path):
    clear_set_aside_record()
    first = tmp_path / "X.mp3"
    first.write_bytes(b"a")
    second = tmp_path / "Y.mp3.part"
    second.write_bytes(b"b")

    moved = [set_aside(first), set_aside(second)]

    assert set_aside_this_run() == moved
    clear_set_aside_record()
    assert set_aside_this_run() == []
