"""Phase 4 step 2: the browser path stops a song after 3 failed tracks in a
row, and a stopped song is retried nowhere (docs/decisions.md, "2026-12-20:
browser path time limits (Phase 4 step 2)", items 3 and 5)."""

from unittest.mock import Mock, patch

import pytest

from packages.configuration.config import BROWSER_CASCADE_ABORT_AFTER
from packages.download_management.direct_api.direct_downloader import BasketTimeoutError
from packages.download_management.direct_api.session_capture import CaptureError
from packages.utils.bot_challenge import BotChallengeError

URL = "https://example.com/song.html"
BROWSER_REASON = f"skipped after {BROWSER_CASCADE_ABORT_AFTER} browser failures in a row"


def tracks(n):
    return [{"name": f"T{i}", "index": str(i)} for i in range(n)]


def automator():
    with patch('karaoke_automator.ConfigurationManager'), \
         patch('karaoke_automator.ChromeManager'), \
         patch('karaoke_automator.LoginManager'), \
         patch('karaoke_automator.ProgressTracker'), \
         patch('karaoke_automator.StatsReporter'), \
         patch('karaoke_automator.FileManager'), \
         patch('karaoke_automator.TrackManager'):
        from karaoke_automator import KaraokeVersionAutomator
        a = KaraokeVersionAutomator(headless=True)
    a.driver, a.track_manager, a.file_manager = Mock(), Mock(), Mock()
    a.driver.get_cookies.return_value = []
    a._track_file_already_exists = Mock(return_value=False)
    return a


def run_helper(a, song, ts, results):
    a._download_single_track = Mock(side_effect=results)
    a._record_skip_due_to_cascade_abort = Mock(wraps=a._record_skip_due_to_cascade_abort)
    with patch("karaoke_automator.time.sleep"):
        a._download_tracks_browser(song, ts, 0)


def test_three_failures_skip_the_rest():
    a = automator()
    song = {"name": "S", "url": URL}
    run_helper(a, song, tracks(5), [False, False, False])
    assert a._download_single_track.call_count == 3
    skipped = a._record_skip_due_to_cascade_abort.call_args_list
    assert [c.args[1]["name"] for c in skipped] == ["T3", "T4"]
    assert all(c.kwargs["reason"] == BROWSER_REASON for c in skipped)


def test_success_resets_count():
    a = automator()
    run_helper(a, {"name": "S", "url": URL}, tracks(6),
               [False, False, True, False, False, True])
    assert a._download_single_track.call_count == 6
    a._record_skip_due_to_cascade_abort.assert_not_called()


def test_run_stopper_propagates():
    a = automator()
    with pytest.raises(BotChallengeError):
        run_helper(a, {"name": "S", "url": URL}, tracks(4),
                   [False, BotChallengeError("CAPTCHA not solved")])
    a._record_skip_due_to_cascade_abort.assert_not_called()


def _fail_and_queue(a):
    def fail(s, t, k):
        a._record_failed_download(s, t, "Download failed")
        return False
    return fail


def test_stopped_song_is_not_retried():
    a = automator()
    song = {"name": "S", "url": URL, "key": 0}
    other = {"name": "S", "url": URL, "key": 2}  # same URL, another key: another song
    a.failed_downloads.append({"song": other, "track": tracks(1)[0], "attempt": 1,
                               "reason": "Download failed"})
    a._download_single_track = Mock(side_effect=_fail_and_queue(a))
    with patch("karaoke_automator.time.sleep"):
        a._download_tracks_browser(song, tracks(5), 0)
    assert [f["song"] for f in a.failed_downloads] == [other]
    assert a._track_reasons[(URL, "3")] == BROWSER_REASON
    assert a._track_reasons[(URL, "4")] == BROWSER_REASON


def test_keyed_song_uses_helper():
    a = automator()
    a._download_tracks_browser = Mock()
    ts = tracks(3)
    a._download_all_tracks({"name": "S", "url": URL, "key": 2}, ts, 2)
    a._download_tracks_browser.assert_called_once()
    assert a._download_tracks_browser.call_args.args[1] == ts


def test_capture_failure_uses_helper():
    a = automator()
    a._download_tracks_browser = Mock()
    ts = tracks(3)
    with patch("packages.download_management.direct_api.session_capture.capture_session",
               side_effect=CaptureError("no mixer")):
        a._download_all_tracks({"name": "S", "url": URL, "key": 0}, ts, 0)
    a._download_tracks_browser.assert_called_once()
    assert a._download_tracks_browser.call_args.args[1] == ts


def _run_direct(a, ts, direct_side_effect):
    a._download_single_track_direct_api = Mock(side_effect=direct_side_effect)
    ctx = Mock(template_params={"prodid": "1", "s": "2"}, cookies={}, ua="UA", mixer_tracks=[])
    with patch("packages.download_management.direct_api.session_capture.capture_session",
               return_value=ctx), \
         patch("packages.download_management.direct_api.direct_downloader.DirectDownloader") as dl_cls, \
         patch("karaoke_automator.time.sleep"):
        dl_cls.return_value.label_unverified = 0
        a._download_all_tracks_direct_api({"name": "S", "url": URL}, ts, 0)


def test_basket_timeout_hands_rest_to_helper():
    a = automator()
    a._download_tracks_browser = Mock()
    ts = tracks(4)
    _run_direct(a, ts, [True, BasketTimeoutError("503")])
    assert a._download_single_track_direct_api.call_count == 2
    a._download_tracks_browser.assert_called_once()
    assert a._download_tracks_browser.call_args.args[1] == ts[1:]


def test_run_wide_switch_counts_the_switching_track():
    a = automator()
    a._download_single_track = Mock(side_effect=[False, False, False])
    ts = tracks(4)
    a._record_skip_due_to_cascade_abort = Mock()
    _run_direct(a, ts, BotChallengeError("basket.php"))
    assert a.direct_api is False
    assert [c.args[1]["name"] for c in a._download_single_track.call_args_list] == [
        "T0", "T1", "T2"]
    assert [c.args[1]["name"] for c in a._record_skip_due_to_cascade_abort.call_args_list] == ["T3"]
