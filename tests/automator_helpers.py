"""Shared builders for tests of KaraokeVersionAutomator's run/song/track flow.

The full __init__ wants a real Chrome driver; make_automator() builds only
what the orchestration methods use.
"""

from unittest.mock import MagicMock

from karaoke_automator import KaraokeVersionAutomator

SONG = {"name": "Test Song", "url": "https://example.com/test-song", "key": 0}
DRUMS = {"name": "Drum Kit", "index": 1}
BASS = {"name": "Bass", "index": 2}


def make_automator():
    a = KaraokeVersionAutomator.__new__(KaraokeVersionAutomator)
    a.download_manager = MagicMock()
    a.download_manager.sanitize_filesystem_name.side_effect = lambda n: n
    a.track_manager = MagicMock()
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
    return a
