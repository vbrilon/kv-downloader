"""Phase 4 step 2: one deadline per browser try (docs/decisions.md,
"2026-12-20: browser path time limits (Phase 4 step 2)")."""

import logging
from unittest.mock import MagicMock, Mock

from packages.configuration.config import BROWSER_TRANSFER_LIMIT
from packages.download_management.download_manager import (
    DownloadManager,
    browser_try_deadline,
)
from packages.file_operations.file_manager import FileManager
from tests.unit.test_browser_file_identity import raw, write_mp3


def test_no_partial_gives_up_90s_after_click():
    assert browser_try_deadline(1000.0, None) == 1090.0


def test_growth_extends_to_stall_limit():
    assert browser_try_deadline(1000.0, 1080.0) == 1110.0  # 80 s + 30 s stall


def test_early_growth_never_shortens_the_base_wait():
    assert browser_try_deadline(1000.0, 1005.0) == 1090.0


def test_growth_capped_at_transfer_limit():
    assert browser_try_deadline(1000.0, 1290.0) == 1300.0


# --- helpers --------------------------------------------------------------

class FakeClock:
    """A monotonic clock that only moves when advanced. at(t, fn) runs fn
    once when the clock first reaches t s after its start; every(fn, until)
    runs fn on each advance up to `until` s."""

    def __init__(self, start=1000.0):
        self.start = self.t = start
        self._at = []
        self._every = []

    def __call__(self):
        return self.t

    def elapsed(self):
        return self.t - self.start

    def at(self, t, fn):
        self._at.append((self.start + t, fn))

    def every(self, fn, until=None):
        self._every.append((fn, None if until is None else self.start + until))

    def advance(self, s):
        target = self.t + s
        while True:
            due = [a for a in self._at if a[0] <= target]
            if not due:
                break
            item = min(due, key=lambda a: a[0])
            self._at.remove(item)
            self.t = max(self.t, item[0])
            item[1]()
        self.t = target
        for fn, until in list(self._every):
            if until is None or self.t <= until:
                fn()


def make_dm(clock):
    dm = DownloadManager(
        driver=Mock(), wait=Mock(), progress_tracker=Mock(),
        file_manager=FileManager(),
        chrome_manager=Mock(), stats_reporter=Mock(),
    )
    dm._clock = clock
    dm._wait_for_check_interval = lambda s: clock.advance(s)
    dm._wait_for_download_readiness = Mock(return_value=True)
    dm._check_and_handle_inline_popups = Mock()
    return dm


def monitor(dm, clock, folder, initial=()):
    ctx = dm._initialize_monitoring_context(
        folder, "Bass", song_name="Song", initial_files=set(initial),
        gate={"names": ["Bass", "Drum Kit"], "expected_key": 0},
        click_at=clock())
    result = {"success": False}
    dm._monitor_download_progress(ctx, 1, result)
    return result


def reasons(dm):
    return [c.kwargs.get("error_message")
            for c in dm.stats_reporter.record_track_completion.call_args_list
            if c.kwargs.get("success") is False]


def grower(path, step=1024):
    def grow():
        if path.exists():
            path.write_bytes(path.read_bytes() + b"\0" * step)
    return grow


# --- the monitor runs to the deadline ---------------------------------------

def test_no_file_gives_up_at_90s(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert 90 <= clock.elapsed() <= 92
    assert reasons(dm) == ["No download file"]


def test_late_matching_file_is_kept(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(75, lambda: write_mp3(tmp_path / raw("Bass")))
    with caplog.at_level(logging.INFO):
        result = monitor(dm, clock, tmp_path)
    assert result["success"] is True
    assert (tmp_path / "Bass.mp3").exists()
    assert "Late file for Bass" in caplog.text


def test_other_track_in_late_window_does_not_end_wait(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(70, lambda: write_mp3(tmp_path / raw("Drum_Kit")))
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert 90 <= clock.elapsed() <= 94
    assert reasons(dm) == ["No download file"]
    assert (tmp_path / raw("Drum_Kit")).exists()


def test_growing_partial_extends_past_90s(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    part = tmp_path / "x.mp3.crdownload"
    part.write_bytes(b"\0" * 1024)
    clock.every(grower(part), until=150)

    def finish():
        part.unlink()
        write_mp3(tmp_path / raw("Bass"))

    clock.at(150, finish)
    with caplog.at_level(logging.INFO):
        result = monitor(dm, clock, tmp_path)
    assert result["success"] is True
    assert "Late file" not in caplog.text


def test_stalled_partial_ends_try(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(20, lambda: (tmp_path / "x.mp3.crdownload").write_bytes(b"\0" * 1024))
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert 90 <= clock.elapsed() <= 94
    assert reasons(dm) == ["Download incomplete"]


def test_partial_that_stops_growing_ends_try_30s_later(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    part = tmp_path / "x.mp3.crdownload"
    part.write_bytes(b"\0" * 1024)
    clock.every(grower(part), until=100)
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert 130 <= clock.elapsed() <= 134
    assert reasons(dm) == ["Download incomplete"]


def test_partial_capped_at_300s(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    part = tmp_path / "x.mp3.crdownload"
    part.write_bytes(b"\0" * 1024)
    clock.every(grower(part))
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is False
    assert 300 <= clock.elapsed() <= 304
    assert reasons(dm) == ["Download incomplete"]


def test_file_found_within_half_a_second_while_partial_grows(tmp_path):
    """Phase 5: polling stays at DOWNLOAD_CHECK_INTERVAL (0.5 s) while a
    partial exists; it used to slow to 2 s, which cost ~1 s per track."""
    clock = FakeClock()
    dm = make_dm(clock)
    part = tmp_path / "x.mp3.crdownload"
    part.write_bytes(b"\0" * 1024)
    clock.every(grower(part), until=10.1)

    def finish():
        part.unlink()
        write_mp3(tmp_path / raw("Bass"))

    clock.at(10.1, finish)
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is True
    assert clock.elapsed() <= 10.6


def test_file_in_last_interval_is_found(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(89.5, lambda: write_mp3(tmp_path / raw("Bass")))
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is True


def test_early_file_not_called_late(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(20, lambda: write_mp3(tmp_path / raw("Bass")))
    dm._wait_for_download_readiness = Mock(side_effect=lambda *a, **k: clock.advance(60))
    with caplog.at_level(logging.INFO):
        result = monitor(dm, clock, tmp_path)
    assert result["success"] is True
    assert "No file for Bass 60 s" not in caplog.text
    assert "Late file" not in caplog.text


def test_leftover_partial_is_not_growth(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    old = tmp_path / "old.mp3.crdownload"
    old.write_bytes(b"\0" * 1024)
    clock.every(grower(old))
    result = monitor(dm, clock, tmp_path, initial={old.name})
    assert result["success"] is False
    assert 90 <= clock.elapsed() <= 94
    assert reasons(dm) == ["No download file"]


def test_renamed_partial_counts_as_growth(tmp_path):
    clock = FakeClock()
    dm = make_dm(clock)
    first = tmp_path / "Unconfirmed 1.crdownload"
    second = tmp_path / "x.mp3.crdownload"
    clock.at(10, lambda: first.write_bytes(b"\0" * 1024))
    clock.at(85, lambda: first.rename(second))
    clock.every(grower(second), until=140)

    def finish():
        second.unlink()
        write_mp3(tmp_path / raw("Bass"))

    clock.at(140, finish)
    result = monitor(dm, clock, tmp_path)
    assert result["success"] is True


# --- the browser path: no separate start detection; bounded join ------------

def _through_download_current_mix(tmp_path, clock, thread):
    dm = make_dm(clock)
    dm.file_manager = MagicMock(wraps=dm.file_manager)
    dm.file_manager.setup_song_folder.return_value = tmp_path
    dm._navigate_and_find_download_button = Mock(return_value=Mock())
    dm._validate_pre_download_requirements = Mock(return_value=True)
    dm._execute_download_action = Mock(side_effect=lambda *a, **k: clock())
    captured = {}

    def fake_start(*args, **kwargs):
        captured.update(kwargs)
        return thread

    dm.start_completion_monitoring = fake_start
    ok = dm.download_current_mix("https://x/song.html", "Bass", song_folder="Song",
                                 track_index=1, song_name="Song",
                                 song_track_names=["Bass"])
    return dm, ok, captured


def test_monitor_gets_the_click_time(tmp_path):
    clock = FakeClock()
    thread = Mock()
    thread.is_alive.return_value = False
    _, _, captured = _through_download_current_mix(tmp_path, clock, thread)
    assert captured["click_at"] == clock()


def test_monitor_join_is_bounded(tmp_path, caplog):
    clock = FakeClock()
    thread = Mock()
    thread.is_alive.return_value = True
    with caplog.at_level(logging.ERROR):
        dm, ok, _ = _through_download_current_mix(tmp_path, clock, thread)
    thread.join.assert_called_once_with(timeout=BROWSER_TRANSFER_LIMIT + 30)
    assert ok is False
    assert "Monitoring for Bass did not finish" in caplog.text
    assert reasons(dm) == ["Monitoring did not finish"]


# --- Task 4: page state when no dialog opens; step 1's minors ----------------

def _click_dm(script_result):
    from unittest.mock import patch

    from selenium.common.exceptions import TimeoutException

    clock = FakeClock()
    dm = make_dm(clock)
    dm.driver.find_elements.return_value = []
    if isinstance(script_result, Exception):
        dm.driver.execute_script.side_effect = script_result
    else:
        dm.driver.execute_script.return_value = script_result
    button = Mock(text="Download")
    button.get_attribute.return_value = ""
    waiter = Mock()
    waiter.until.side_effect = TimeoutException()
    with patch("packages.download_management.download_manager.js_click_with_scroll",
               return_value=True), \
         patch("packages.download_management.download_manager.WebDriverWait",
               return_value=waiter):
        return dm._execute_download_click(button)


def test_no_dialog_logs_page_state(caplog):
    with caplog.at_level(logging.WARNING):
        _click_dm({"readyState": "complete", "mixer": "object"})
    lines = [r.getMessage() for r in caplog.records if "No-dialog page state" in r.getMessage()]
    assert len(lines) == 1 and "readyState" in lines[0]


def test_no_dialog_probe_error_is_harmless():
    assert isinstance(_click_dm(RuntimeError("script failed")), float)


def test_stray_logged_once(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    clock.at(1, lambda: write_mp3(tmp_path / raw("Drum_Kit")))
    clock.at(11, lambda: write_mp3(tmp_path / raw("Bass")))
    with caplog.at_level(logging.INFO):
        monitor(dm, clock, tmp_path)
    found = [r for r in caplog.records
             if "Found NEW completed download" in r.getMessage() and "Drum_Kit" in r.getMessage()]
    assert len(found) == 1


def test_no_list_warning_once(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    # Two new files in one check: the old code warned once per file classified.
    clock.at(1, lambda: (write_mp3(tmp_path / raw("Drum_Kit")),
                         write_mp3(tmp_path / raw("Bass"))))
    with caplog.at_level(logging.WARNING):
        ctx = dm._initialize_monitoring_context(
            tmp_path, "Bass", song_name="Song", initial_files=set(),
            gate={"names": [], "expected_key": 0}, click_at=clock())
        dm._monitor_download_progress(ctx, 1, {"success": False})
    warnings = [r for r in caplog.records if "no song track list" in r.getMessage()]
    assert len(warnings) == 1


def test_classify_download_logs_nothing(caplog):
    from packages.download_management.download_manager import classify_download
    with caplog.at_level(logging.DEBUG):
        classify_download(raw("Bass"), "Synth Bass", None, 0)
    assert "no song track list" not in caplog.text


def test_not_renamed_says_target_exists(tmp_path, caplog):
    clock = FakeClock()
    dm = make_dm(clock)
    write_mp3(tmp_path / "Bass.mp3")
    accepted = write_mp3(tmp_path / raw("Bass"))
    ctx = dm._initialize_monitoring_context(
        tmp_path, "Bass", song_name="Song", initial_files={"Bass.mp3"},
        gate={"names": ["Bass"], "expected_key": 0}, click_at=clock())
    dm._clean_downloaded_files = Mock(return_value={})
    with caplog.at_level(logging.ERROR):
        assert dm._handle_completed_download(accepted, ctx, 1) is False
    assert "Bass.mp3 already exists" in caplog.text
