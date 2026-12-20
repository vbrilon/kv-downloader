#!/usr/bin/env python3
"""
Test song-specific folder creation and organization
Validates that downloads are organized into song-specific folders
"""

import sys
import time
from pathlib import Path

import pytest

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))
from karaoke_automator import KaraokeVersionAutomator
from packages.configuration import DOWNLOAD_FOLDER
from tests.automator_helpers import write_track


@pytest.mark.live
def test_song_folder_extraction():
    """Test extracting song information from URLs"""
    print("📁 TESTING SONG FOLDER EXTRACTION")
    print("Testing URL parsing and folder name generation")
    print("="*60)

    automator = None
    try:
        try:
            automator = KaraokeVersionAutomator(headless=True)
        except Exception as e:
            pytest.skip(f"Could not initialize KaraokeVersionAutomator: {e}")

        test_cases = [
            {
                'url': 'https://www.karaoke-version.com/custombackingtrack/jimmy-eat-world/the-middle.html',
                'expected_song': 'The Middle',
                'expected_artist': 'Jimmy Eat World'
            },
            {
                'url': 'https://www.karaoke-version.com/custombackingtrack/chappell-roan/pink-pony-club.html',
                'expected_song': 'Pink Pony Club',
                'expected_artist': 'Chappell Roan'
            },
            {
                'url': 'https://www.karaoke-version.com/custombackingtrack/taylor-swift/shake-it-off.html',
                'expected_song': 'Shake It Off',
                'expected_artist': 'Taylor Swift'
            }
        ]

        failures = []

        for i, test_case in enumerate(test_cases, 1):
            print(f"{i}️⃣ Testing URL: {test_case['url']}")

            folder_name = automator.download_manager.extract_song_folder_name(test_case['url'])
            print(f"   Generated folder: '{folder_name}'")

            folder_normalized = folder_name.lower().replace(' ', '').replace('-', '')
            song_normalized = test_case['expected_song'].lower().replace(' ', '').replace('-', '')
            artist_normalized = test_case['expected_artist'].lower().replace(' ', '').replace('-', '')

            song_only_match = song_normalized in folder_normalized and artist_normalized not in folder_normalized
            full_match = song_normalized in folder_normalized and artist_normalized in folder_normalized

            if song_only_match or full_match:
                format_type = "song-only" if song_only_match else "artist-song"
                print(f"   ✅ Valid folder name ({format_type} format)")
            else:
                failures.append(
                    f"{test_case['url']}: generated {folder_name!r}, expected to contain "
                    f"{test_case['expected_song']!r}"
                )
                print(f"   ❌ Invalid folder name (expected song: '{test_case['expected_song']}')")

        print(f"\n📊 URL Extraction Results: {len(test_cases) - len(failures)}/{len(test_cases)} successful")
        assert not failures, "Folder extraction failures:\n  - " + "\n  - ".join(failures)

    finally:
        if automator is not None:
            try:
                automator.driver.quit()
            except Exception:
                pass

def _driver_is_alive(driver):
    """Return True if the ChromeDriver session is still responsive."""
    try:
        _ = driver.current_url
        return True
    except Exception:
        return False


@pytest.mark.live
def test_song_folder_creation():
    """Test actual song folder creation and download organization."""
    from selenium.common.exceptions import WebDriverException

    print("\n📂 TESTING SONG FOLDER CREATION")
    print("Testing folder creation and download organization")
    print("="*60)

    automator = None
    try:
        try:
            automator = KaraokeVersionAutomator(headless=True)
        except Exception as e:
            pytest.skip(f"Could not initialize KaraokeVersionAutomator: {e}")

        try:
            login_ok = automator.login()
        except Exception as e:
            pytest.skip(f"Live login raised an exception: {e}")
        if not login_ok:
            pytest.skip("Live login to karaoke-version.com failed (credentials/network)")
        print("✅ Login successful")

        song_url = "https://www.karaoke-version.com/custombackingtrack/jimmy-eat-world/the-middle.html"
        try:
            tracks = automator.get_available_tracks(song_url)
        except Exception as e:
            pytest.skip(f"Track discovery raised an exception: {e}")
        assert tracks, f"No tracks found at {song_url}"
        print(f"✅ Found {len(tracks)} tracks")

        bass_tracks = [t for t in tracks if 'bass' in t['name'].lower()]
        assert bass_tracks, "No bass track found in track list"
        bass_track = bass_tracks[0]
        print(f"🎸 Using bass track: {bass_track['name']}")

        try:
            soloed = automator.solo_track(bass_track, song_url)
        except WebDriverException as e:
            pytest.skip(f"WebDriver lost while soloing track: {e}")
        if not soloed and not _driver_is_alive(automator.driver):
            pytest.skip("Chrome session died during solo — treating as environmental")
        assert soloed, f"solo_track failed for {bass_track['name']}"
        print("✅ Bass track soloed")

        print("📁 Testing download with song folder...")
        time.sleep(2)  # Wait for UI update

        # track_index is required so the manager skips the legacy fallback path
        # that relies on a `tracks` attribute the DI ProgressTrackerAdapter does
        # not expose. track_name must match the soloed track because the
        # download manager verifies the active selection before downloading.
        try:
            auto_ok = automator.download_manager.download_current_mix(
                song_url,
                track_name=bass_track['name'],
                song_folder=None,  # auto-extract
                track_index=bass_track['index'],
            )
        except WebDriverException as e:
            pytest.skip(f"WebDriver lost during auto-folder download: {e}")
        if not auto_ok and not _driver_is_alive(automator.driver):
            pytest.skip("Chrome session died during download — treating as environmental")
        assert auto_ok, "download_current_mix returned False (auto-extracted folder)"
        print("✅ Download initiated with song folder")

        base_download_folder = Path(DOWNLOAD_FOLDER)
        song_folders = [f for f in base_download_folder.iterdir() if f.is_dir()]

        print("\n📊 Song folder creation results:")
        print(f"Base download folder: {base_download_folder}")
        print(f"Created folders: {len(song_folders)}")
        for folder in song_folders:
            print(f"  📁 {folder.name}")

        middle_folders = [
            f for f in song_folders
            if 'middle' in f.name.lower()
            or ('jimmy' in f.name.lower() and 'eat' in f.name.lower())
        ]
        assert middle_folders, (
            f"Auto-extracted song folder for The Middle not found in {base_download_folder}; "
            f"existing folders: {[f.name for f in song_folders]}"
        )
        print(f"✅ Found song folder: {middle_folders[0].name}")

        print("\n📂 Testing custom folder name...")
        try:
            custom_ok = automator.download_manager.download_current_mix(
                song_url,
                track_name=bass_track['name'],
                song_folder="Custom Test Folder",
                track_index=bass_track['index'],
            )
        except WebDriverException as e:
            pytest.skip(f"WebDriver lost during custom-folder download: {e}")
        if not custom_ok and not _driver_is_alive(automator.driver):
            pytest.skip("Chrome session died during custom-folder download — treating as environmental")
        assert custom_ok, "download_current_mix returned False (custom folder)"
        custom_folder = base_download_folder / "Custom Test Folder"
        assert custom_folder.exists(), (
            f"Custom folder {custom_folder} was not created during download"
        )
        print(f"✅ Custom folder created: {custom_folder.name}")

    finally:
        if automator is not None:
            try:
                automator.driver.quit()
            except Exception:
                pass

def test_apostrophe_titlecase_in_generated_names():
    """Folder names from URLs must NOT capitalize letters after apostrophes.

    Regression: str.title() treats apostrophes as word boundaries, so it would
    turn "don't" into "Don'T". We use string.capwords (split on whitespace only)
    so contractions render correctly.
    """
    from packages.configuration.config_manager import ConfigurationManager
    cm = ConfigurationManager()

    # Song-only mode (typical case when names don't conflict)
    name = cm._generate_name_from_url(
        "https://www.karaoke-version.com/custombackingtrack/electric-light-orchestra/don-t-bring-me-down.html"
    )
    assert name == "Don't Bring Me Down", f"Expected 'Don't Bring Me Down', got {name!r}"

    # Same with several other contractions to lock the behavior
    cases = [
        ("https://www.karaoke-version.com/custombackingtrack/billie-eilish/i-m-not-ok.html",
         "I'm Not Ok"),
        ("https://www.karaoke-version.com/custombackingtrack/the-temptations/it-s-getting-better.html",
         "It's Getting Better"),
        ("https://www.karaoke-version.com/custombackingtrack/queen/we-re-the-champions.html",
         "We're The Champions"),
    ]
    for url, expected in cases:
        got = cm._generate_name_from_url(url)
        assert got == expected, f"For {url}: expected {expected!r}, got {got!r}"

    # Artist-mode (when conflicts force include_artist=True): apostrophe handling
    # must work in both halves of the "Artist - Song" string.
    artist_song = cm._generate_name_from_url(
        "https://www.karaoke-version.com/custombackingtrack/d-angelo/don-t-leave-me.html",
        include_artist=True,
    )
    # Only assert that the song half doesn't have "Don'T"
    assert "Don't" in artist_song, f"Song half should be 'Don't', got {artist_song!r}"
    assert "Don'T" not in artist_song, f"Got the title()-style miscapitalization: {artist_song!r}"


def test_crdownload_is_set_aside_not_deleted(tmp_path, monkeypatch):
    """A .crdownload at song start can be a finished track reverted to its
    temp name: it is set aside as .leftover with its bytes, never deleted,
    and finished .mp3 files are left alone."""
    import packages.configuration.config as cfg
    from packages.file_operations.file_manager import FileManager

    monkeypatch.setattr(cfg, 'DOWNLOAD_FOLDER', str(tmp_path))

    song_dir = tmp_path / "Test Song"
    song_dir.mkdir()
    (song_dir / "Bass.mp3").write_bytes(b"x" * 100)              # finished
    (song_dir / "Drum Kit.mp3").write_bytes(b"x" * 100)          # finished
    (song_dir / "Piano.mp3.crdownload").write_bytes(b"y" * 50)   # partial
    (song_dir / "Vocal.mp3.crdownload").write_bytes(b"y" * 50)   # partial

    FileManager().cleanup_partial_downloads("Test Song")

    remaining = sorted(p.name for p in song_dir.iterdir())
    assert remaining == [
        "Bass.mp3", "Drum Kit.mp3",
        "Piano.mp3.crdownload.leftover", "Vocal.mp3.crdownload.leftover",
    ], f"Got {remaining}"
    assert (song_dir / "Piano.mp3.crdownload.leftover").read_bytes() == b"y" * 50
    assert (song_dir / "Vocal.mp3.crdownload.leftover").read_bytes() == b"y" * 50
    assert (song_dir / "Bass.mp3").read_bytes() == b"x" * 100


def test_cleanup_partial_downloads_handles_missing_folder(tmp_path, monkeypatch):
    """Not an error if the song folder doesn't exist yet."""
    import packages.configuration.config as cfg
    from packages.file_operations.file_manager import FileManager

    monkeypatch.setattr(cfg, 'DOWNLOAD_FOLDER', str(tmp_path))
    # Should not raise
    FileManager().cleanup_partial_downloads("Nonexistent Song")


def test_setup_file_management_keeps_existing_tracks(tmp_path, monkeypatch):
    """The legacy browser path's real folder-setup chain (DownloadManager ->
    FileManagerAdapter -> FileManager) must return the song folder and never
    wipe tracks already in it."""
    from unittest.mock import Mock

    import packages.configuration.config as cfg
    from packages.di.adapters import FileManagerAdapter
    from packages.download_management.download_manager import DownloadManager
    from packages.file_operations.file_manager import FileManager

    monkeypatch.setattr(cfg, 'DOWNLOAD_FOLDER', str(tmp_path))

    song_dir = tmp_path / "Test Song"
    song_dir.mkdir()
    existing = song_dir / "Bass.mp3"
    existing.write_bytes(b"x" * 100)

    dm = DownloadManager(
        driver=Mock(), wait=Mock(), progress_tracker=Mock(),
        file_manager=FileManagerAdapter(FileManager()),
        chrome_manager=Mock(), stats_reporter=Mock(),
    )

    song_path = dm._setup_file_management("Test Song")

    assert song_path == song_dir
    assert existing.exists(), "Existing track was removed by folder setup"


def test_track_file_already_exists(tmp_path, monkeypatch):
    """_track_file_already_exists checks the right path: <DOWNLOAD_FOLDER>/<song name>/<track>.mp3."""
    import packages.configuration.config as cfg
    monkeypatch.setattr(cfg, 'DOWNLOAD_FOLDER', str(tmp_path))

    # Build only the parts of KaraokeVersionAutomator we need — full init wants a real driver.
    from karaoke_automator import KaraokeVersionAutomator
    automator = KaraokeVersionAutomator.__new__(KaraokeVersionAutomator)
    # download_manager.extract_song_folder_name is the fallback; not used here
    # because song['name'] is set.
    automator.download_manager = None

    song = {'name': 'Test Song', 'url': 'https://example.com/song'}
    (tmp_path / "Test Song").mkdir()
    write_track(tmp_path / "Test Song" / "Bass.mp3")
    (tmp_path / "Test Song" / "Click.mp3").write_bytes(b"x" * 100)  # junk: not present

    assert automator._track_file_already_exists(song, "Bass") is True
    assert automator._track_file_already_exists(song, "Drum Kit") is False
    assert automator._track_file_already_exists(song, "Click") is False

def test_setup_song_folder_raises_when_it_cannot_create(tmp_path, monkeypatch):
    """A song folder that can't be created fails; tracks must never fall
    back to the library root, where they'd overwrite other songs' tracks."""
    import packages.configuration.config as cfg
    from packages.file_operations.file_manager import FileManager

    monkeypatch.setattr(cfg, 'DOWNLOAD_FOLDER', str(tmp_path))
    (tmp_path / "Test Song").write_bytes(b"not a folder")

    with pytest.raises(OSError):
        FileManager().setup_song_folder("Test Song")

    assert [p.name for p in tmp_path.iterdir()] == ["Test Song"]


if __name__ == "__main__":
    print("📁 SONG FOLDER FUNCTIONALITY TESTS")
    print("="*60)

    failures = []
    for name, fn in [
        ("URL Extraction", test_song_folder_extraction),
        ("Folder Creation", test_song_folder_creation),
    ]:
        try:
            fn()
            print(f"{name}: SUCCESS")
        except (AssertionError, pytest.skip.Exception) as e:
            failures.append((name, e))
            print(f"{name}: FAILED — {e}")

    print("="*60)
    sys.exit(0 if not failures else 1)
