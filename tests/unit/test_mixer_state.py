"""Key and intro count must be right on the page before a browser download.

The page can hold the wrong ones: a reload (mid-song Fastly challenge,
headless CAPTCHA swap, Tier 2 retry of an earlier song) or the site
remembering a song's earlier key (docs/site-flow/2026-05-09-mixer-state-capture.md,
"Live check, fix 4"); before fix 4, browser downloads were saved that way as
success (findings F9, F19: docs/investigations/2026-12-19-codebase-review-findings.md).
"""

from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import (
    InvalidSessionIdException,
    JavascriptException,
    TimeoutException,
)

from karaoke_automator import MIXER_STATE_REASON
from packages.track_management.track_manager import MixerState, TrackManager
from tests.automator_helpers import BASS, make_automator

URL = "https://example.com/song.html"


def _until_truthy(driver):
    """Stand-in for WebDriverWait(...).until: retry the condition until it is truthy."""

    def until(condition):
        for _ in range(5):
            value = condition(driver)
            if value:
                return value
        raise TimeoutException("never ready")

    return until


def _read(script_results, current_url=URL):
    driver = Mock(current_url=current_url)
    driver.execute_script.side_effect = script_results
    tm = TrackManager(driver, Mock())
    with patch("packages.track_management.track_manager.WebDriverWait") as wait:
        wait.return_value.until.side_effect = _until_truthy(driver)
        return tm.read_mixer_state(URL), driver


class TestReadMixerState:
    def test_reads_state(self):
        state, _ = _read([{"precount": "1", "pitch": 2, "box": True}])
        assert state == MixerState("1", 2, True)

    def test_float_pitch_becomes_int(self):
        state, _ = _read([{"precount": "1", "pitch": 2.0, "box": True}])
        assert state.pitch == 2 and isinstance(state.pitch, int)

    def test_fractional_pitch_is_unknown(self):
        state, _ = _read([{"precount": "1", "pitch": 1.5, "box": True}])
        assert state.pitch is None

    def test_no_checkbox(self):
        state, _ = _read([{"precount": "0", "pitch": 0, "box": False}])
        assert state.has_precount_box is False

    def test_waits_until_mixer_built(self):
        state, driver = _read([None, None, {"precount": "1", "pitch": 0, "box": True}])
        assert state == MixerState("1", 0, True)
        assert driver.execute_script.call_count == 3

    def test_mixer_never_ready_returns_unknown(self):
        state, _ = _read([None] * 5)
        assert state == MixerState(None, None, True)

    def test_js_error_returns_unknown(self):
        state, _ = _read(JavascriptException("boom"))
        assert state == MixerState(None, None, True)

    def test_chrome_gone_is_reraised(self):
        with pytest.raises(InvalidSessionIdException):
            _read(InvalidSessionIdException("gone"))

    def test_navigates_when_on_another_page(self):
        state, driver = _read(
            [{"precount": "1", "pitch": 0, "box": True}],
            current_url="https://example.com/other.html",
        )
        driver.get.assert_called_once_with(URL)
        names = [c[0] for c in driver.method_calls]
        assert names.index("get") < names.index("execute_script")


# --- Task 2: the check before every browser download -----------------------

SONG0 = {"name": "Tush", "url": "https://example.com/tush", "key": 0}
SONG2 = {"name": "Tush", "url": "https://example.com/tush", "key": 2}


@pytest.fixture
def automator(tmp_path, monkeypatch):
    import packages.configuration.config as cfg

    monkeypatch.setattr(cfg, "DOWNLOAD_FOLDER", str(tmp_path))
    a = make_automator()
    a._setup_mixer_controls = Mock()
    return a


def _reads(a, *states):
    a.track_manager.read_mixer_state.side_effect = [MixerState(*s) for s in states]


class TestEnsureMixerState:
    def test_matching_state_skips_setup(self, automator):
        _reads(automator, ("1", 0, True))
        assert automator._ensure_mixer_state(SONG0) is True
        automator._setup_mixer_controls.assert_not_called()
        automator.track_manager.verify_song_access.assert_not_called()

    def test_reset_precount_is_reapplied(self, automator):
        _reads(automator, ("0", 0, True), ("1", 0, True))
        assert automator._ensure_mixer_state(SONG0) is True
        automator.track_manager.verify_song_access.assert_called_once_with(SONG0["url"])
        automator._setup_mixer_controls.assert_called_once_with(SONG0, 0)

    def test_reset_key_is_reapplied(self, automator):
        _reads(automator, ("1", 0, True), ("1", 2, True))
        assert automator._ensure_mixer_state(SONG2) is True
        automator._setup_mixer_controls.assert_called_once_with(SONG2, 2)

    def test_still_wrong_after_setup_fails(self, automator):
        _reads(automator, ("1", 0, True), ("1", 0, True))
        assert automator._ensure_mixer_state(SONG2) is False

    def test_key_zero_needs_a_readable_pitch(self, automator):
        # The site remembers a song's key across page loads, so an unreadable
        # pitch on a key-0 song may be an earlier +2: not accepted.
        _reads(automator, ("1", None, True), ("1", None, True))
        assert automator._ensure_mixer_state(SONG0) is False

    def test_key_zero_stale_pitch_is_reset(self, automator):
        _reads(automator, ("1", 2, True), ("1", 0, True))
        assert automator._ensure_mixer_state(SONG0) is True
        automator._setup_mixer_controls.assert_called_once_with(SONG0, 0)

    def test_no_checkbox_skips_precount(self, automator):
        _reads(automator, (None, 0, False))
        assert automator._ensure_mixer_state(SONG0) is True

    def test_unreadable_state_with_key_fails(self, automator):
        _reads(automator, (None, None, True), (None, None, True))
        assert automator._ensure_mixer_state(SONG2) is False


class TestBrowserDownloadChecksMixerState:
    def test_browser_download_not_attempted_on_mismatch(self, automator):
        automator._ensure_mixer_state = Mock(return_value=False)
        assert automator._download_single_track(SONG0, BASS, 0) is False
        automator.download_manager.download_current_mix.assert_not_called()
        automator.track_manager.ensure_only_track_active.assert_not_called()
        assert automator.failed_downloads[0]["reason"] == MIXER_STATE_REASON

    def test_retry_checks_state_for_its_own_song(self, automator):
        _reads(automator, ("1", 0, True), ("1", 0, True))
        assert automator._attempt_track_download(SONG2, BASS, 2) is False
        automator.track_manager.read_mixer_state.assert_called_with(SONG2["url"])
        automator.download_manager.download_current_mix.assert_not_called()


class TestEnsureMixerStateGate2:
    def test_unreadable_state_with_key_zero_fails(self, automator):
        _reads(automator, (None, None, True), (None, None, True))
        assert automator._ensure_mixer_state(SONG0) is False

    def test_reload_error_fails_the_track_not_the_song(self, automator):
        from selenium.common.exceptions import WebDriverException

        _reads(automator, ("0", 0, True))
        automator.track_manager.verify_song_access.side_effect = WebDriverException("net down")
        assert automator._ensure_mixer_state(SONG0) is False

    def test_reload_bot_check_still_stops_the_run(self, automator):
        from packages.utils.bot_challenge import BotChallengeError

        _reads(automator, ("0", 0, True))
        automator.track_manager.verify_song_access.side_effect = BotChallengeError("captcha")
        with pytest.raises(BotChallengeError):
            automator._ensure_mixer_state(SONG0)

    def test_missing_checkbox_with_count_in_off_warns(self, automator, caplog):
        _reads(automator, ("0", 0, False))
        assert automator._ensure_mixer_state(SONG0) is True
        assert any(
            r.levelname == "WARNING" and "no intro-count checkbox" in r.getMessage()
            for r in caplog.records
        )


class TestAdjustKeyToZero:
    """The site keeps a song's key across page loads (smoke 2026-12-20:
    +2 survived a refresh), so key 0 must be set, not assumed."""

    def _page_at(self, key):
        up, down = Mock(), Mock()
        up.get_attribute.return_value = "mixer.changePitch(mixer.pitch + 1)"
        down.get_attribute.return_value = "mixer.changePitch(mixer.pitch - 1)"
        value = Mock()
        value.text = str(key)
        container = Mock()
        container.find_element.return_value = value
        driver = Mock(current_url=URL)
        driver.find_element.return_value = container
        driver.find_elements.return_value = [up, down]
        return driver, up, down, value

    def test_page_at_plus_two_is_brought_down_to_zero(self):
        driver, up, down, value = self._page_at(2)

        def click():
            value.text = str(int(value.text) - 1)

        down.click.side_effect = click
        with patch("packages.track_management.track_manager.time.sleep"):
            assert TrackManager(driver, Mock()).adjust_key(URL, 0) is True
        assert down.click.call_count == 2
        up.click.assert_not_called()
