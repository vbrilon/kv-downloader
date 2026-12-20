"""Key and intro count must be right on the page before a browser download.

A page reload (mid-song Fastly challenge, headless CAPTCHA swap, Tier 2
retry of an earlier song) resets the key to 0 and the intro count to the
page default; before fix 4, later browser downloads were saved that way as
success (findings F9, F19: docs/investigations/2026-12-19-codebase-review-findings.md).
"""

from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import (
    InvalidSessionIdException,
    JavascriptException,
    TimeoutException,
)

from packages.track_management.track_manager import MixerState, TrackManager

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
