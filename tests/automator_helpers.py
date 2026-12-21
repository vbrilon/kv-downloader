"""Shared builders for tests of KaraokeVersionAutomator's run/song/track flow.

The full __init__ wants a real Chrome driver; make_automator() builds only
what the orchestration methods use.
"""

from pathlib import Path
from unittest.mock import MagicMock

from karaoke_automator import KaraokeVersionAutomator
from packages.track_management.track_manager import MixerState
from packages.utils.track_files import MIN_TRACK_BYTES

SONG = {"name": "Test Song", "url": "https://example.com/test-song", "key": 0}
DRUMS = {"name": "Drum Kit", "index": 1}
BASS = {"name": "Bass", "index": 2}

# The smallest file that counts as a downloaded track (is_usable_track).
FAKE_MP3 = b"ID3" + b"\x00" * MIN_TRACK_BYTES


def write_track(path: Path, data: bytes = FAKE_MP3) -> Path:
    """Put a file on disk that counts as a downloaded track."""
    path.write_bytes(data)
    return path


def make_automator():
    a = KaraokeVersionAutomator.__new__(KaraokeVersionAutomator)
    a.download_manager = MagicMock()
    a.download_manager.sanitize_filesystem_name.side_effect = lambda n: n
    a.track_manager = MagicMock()
    a.track_manager.read_mixer_state.return_value = MixerState("1", 0, True)
    a.file_manager = MagicMock()
    a.failed_downloads = []
    a.max_tracks_per_song = None
    a._song_tracks = []
    a._downloaded = set()
    a.progress = None
    a.stats = MagicMock()
    a.show_progress = True
    a._track_reasons = {}
    a._final_missing = []
    a._song_failures = []
    a._flag_error = None
    a._abort_reason = None
    a._run_stopped = False
    a.keep_leftovers = False
    a._leftovers_deleted = []
    a._leftovers_kept = []
    return a
