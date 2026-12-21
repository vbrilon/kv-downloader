"""Parsing the site's download filename into (track label, key), and
matching a label against a song's track names. Used by the browser path's
file-identity gate and by the direct path's label check."""

import pytest

from packages.download_management.direct_api.direct_downloader import (
    extract_track_label,
    identify_track_name,
    parse_download_filename,
)

SONG = "Creedence_Clearwater_Revival_Fortunate_Son"


def test_plain_label():
    assert parse_download_filename(f"{SONG}(Drum_Kit_Custom_Backing_Track).mp3") == ("Drum Kit", 0)


def test_keyed_label_plus():
    assert parse_download_filename(f"{SONG}(Bass_Custom_Backing_Track+2).mp3") == ("Bass", 2)


def test_keyed_label_minus():
    assert parse_download_filename(f"{SONG}(Bass_Custom_Backing_Track-3).mp3") == ("Bass", -3)


def test_chrome_duplicate_suffix():
    assert parse_download_filename(f"{SONG}(Bass_Custom_Backing_Track) (1).mp3") == ("Bass", 0)
    assert parse_download_filename(f"{SONG}(Bass_Custom_Backing_Track+2) (12).mp3") == ("Bass", 2)


def test_title_with_parentheses():
    name = "Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3"
    assert parse_download_filename(name) == ("Bass", 0)


@pytest.mark.parametrize("name", [
    "Bass.mp3",
    "song.mp3",
    None,
    "x(Bass_Custom_Backing_Track).wav",
    "Jimmy_Eat_World_The_Middle(Custom_Backing_Track-1).mp3",
])
def test_no_label(name):
    assert parse_download_filename(name) is None


def test_direct_path_keyed_url_still_none():
    url = "https://c/sl/k/abc/x(Bass_Custom_Backing_Track+2).mp3"
    assert extract_track_label(url) is None


def test_identify_click_by_containment():
    assert identify_track_name("Click", ["Intro count Click", "Bass"]) == 0


def test_identify_punctuation():
    assert identify_track_name("Arr Electric Guitar", ["Arr. Electric Guitar", "Bass"]) == 0


def test_identify_exact_beats_containment():
    assert identify_track_name("Lead Vocal", ["Lead Vocal (ad lib)", "Lead Vocal"]) == 1


def test_identify_ambiguous():
    assert identify_track_name("Bass", ["Bass", "Bass"]) is None
    assert identify_track_name("Guitar", ["Electric Guitar", "Acoustic Guitar"]) is None


def test_identify_unknown():
    assert identify_track_name("Kazoo", ["Bass"]) is None
    assert identify_track_name(None, ["Bass"]) is None
