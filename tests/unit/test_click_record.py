"""Click recorder: evidence for whether a click that gets no dialog sent the
render request (docs/known-issues.md, "First browser download click can get
no dialog"). Logging only; no download behaviour depends on it."""

import logging
from unittest.mock import Mock, patch

from selenium.common.exceptions import TimeoutException

from packages.download_management.download_manager import (
    CLICK_RECORDER_JS,
    summarize_click_record,
)
from tests.unit.test_browser_time_limits import FakeClock, make_dm


def test_summary_of_a_good_click():
    record = {"t0": 1000, "events": [
        {"kind": "click", "t": 0, "target": "A", "trusted": False},
        {"kind": "getMix", "t": 1},
        {"kind": "editMix", "t": 2},
        {"kind": "xhr", "t": 3, "method": "GET", "path": "/basket.php", "id": 1},
        {"kind": "xhr-done", "t": 5210, "path": "/basket.php", "id": 1, "status": 200},
    ]}
    assert summarize_click_record(record) == (
        "click A (untrusted) +0 ms, getMix +1 ms, editMix +2 ms, "
        "XHR GET /basket.php #1 +3 ms, #1 → 200 +5210 ms")


def test_summary_marks_a_request_with_no_reply_as_pending():
    record = {"t0": 0, "events": [
        {"kind": "fetch", "t": 4, "path": "/basket.php", "id": 1},
    ]}
    assert summarize_click_record(record) == (
        "FETCH /basket.php #1 +4 ms, #1 → pending")


def test_pending_is_per_request_not_per_path():
    record = {"t0": 0, "events": [
        {"kind": "xhr", "t": 1, "method": "GET", "path": "/basket.php", "id": 1},
        {"kind": "xhr-done", "t": 5, "path": "/basket.php", "id": 1, "status": 200},
        {"kind": "xhr", "t": 9, "method": "GET", "path": "/basket.php", "id": 2},
    ]}
    assert summarize_click_record(record).endswith("#2 → pending")


def test_reply_to_an_earlier_click_is_marked_stale_and_hides_nothing():
    record = {"t0": 0, "events": [
        {"kind": "stale-xhr-done", "t": 40, "path": "/basket.php", "id": 3, "status": 200},
        {"kind": "xhr", "t": 900, "method": "GET", "path": "/basket.php", "id": 1},
    ]}
    assert summarize_click_record(record) == (
        "stale reply /basket.php #3 → 200 +40 ms (an earlier click's request), "
        "XHR GET /basket.php #1 +900 ms, #1 → pending")


def test_summary_of_nothing_recorded():
    assert summarize_click_record({"t0": 0, "events": []}) == (
        "nothing recorded: no click event, no getMix, no request")


def test_summary_without_a_record():
    assert summarize_click_record(None) == "no record (recorder not installed)"


def test_summary_never_shows_a_query_string():
    record = {"t0": 0, "events": [
        {"kind": "xhr", "t": 1, "method": "GET", "path": "/basket.php?s=1&bkac=x", "id": 1},
        {"kind": "stale-xhr-done", "t": 9, "path": "/basket.php?s=1", "id": 2, "status": 200},
    ]}
    summary = summarize_click_record(record)
    assert "?" not in summary and "bkac" not in summary


def _click(modal_opens, script_side_effect=None):
    clock = FakeClock()
    dm = make_dm(clock)
    dm.driver.find_elements.return_value = []
    calls = []

    def script(js, *args):
        calls.append(js)
        if script_side_effect:
            raise script_side_effect
        if js is CLICK_RECORDER_JS:
            return True
        if "__kvClickRecord" in js:
            return {"t0": 0, "events": [{"kind": "getMix", "t": 1}]}
        return {"readyState": "complete"}

    dm.driver.execute_script.side_effect = script
    button = Mock(text="Download")
    button.get_attribute.return_value = ""
    waiter = Mock()
    if not modal_opens:
        waiter.until.side_effect = TimeoutException()

    def click(*a, **k):
        calls.append("CLICK")
        return True

    with patch("packages.download_management.download_manager.js_click_with_scroll",
               side_effect=click), \
         patch("packages.download_management.download_manager.WebDriverWait",
               return_value=waiter):
        result = dm._execute_download_click(button)
    return result, calls


def _record_lines(caplog):
    return [r.getMessage() for r in caplog.records if "Click record" in r.getMessage()]


def test_recorder_installed_before_the_click():
    _, calls = _click(modal_opens=True)
    assert calls.index(CLICK_RECORDER_JS) < calls.index("CLICK")


def test_good_click_logs_its_record(caplog):
    with caplog.at_level(logging.INFO):
        _click(modal_opens=True)
    assert _record_lines(caplog) == ["🔎 Click record (dialog opened): getMix +1 ms"]


def test_missed_click_logs_its_record(caplog):
    with caplog.at_level(logging.INFO):
        _click(modal_opens=False)
    assert _record_lines(caplog) == ["🔎 Click record (no dialog): getMix +1 ms"]


def test_recorder_failure_never_stops_the_click(caplog):
    with caplog.at_level(logging.INFO):
        result, calls = _click(modal_opens=True,
                               script_side_effect=RuntimeError("script failed"))
    assert "CLICK" in calls
    assert isinstance(result, float)
    assert _record_lines(caplog) == ["🔎 Click record (dialog opened): unavailable"]


def test_failed_try_reads_the_record_again(tmp_path, caplog):
    from tests.unit.test_browser_time_limits import monitor

    clock = FakeClock()
    dm = make_dm(clock)
    dm.driver.execute_script.return_value = {"t0": 0, "events": [
        {"kind": "xhr", "t": 1, "method": "GET", "path": "/basket.php", "id": 1},
        {"kind": "xhr-done", "t": 70000, "path": "/basket.php", "id": 1, "status": 503},
    ]}
    with caplog.at_level(logging.INFO):
        result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert _record_lines(caplog) == [
        "🔎 Click record (end of failed try): XHR GET /basket.php #1 +1 ms, #1 → 503 +70000 ms"]
