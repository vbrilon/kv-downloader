"""Phase 6 small fixes: Ctrl-C through the inline-popup closer (it now runs on
the main thread before each click), one unreadable partial no longer hides
the others, and the readiness warning prints whole seconds."""

import logging
import pathlib
from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import TimeoutException

from packages.download_management.download_manager import DownloadManager


def make_dm(driver=None):
    return DownloadManager(
        driver=driver or Mock(), wait=Mock(), progress_tracker=Mock(),
        file_manager=Mock(), chrome_manager=Mock(), stats_reporter=Mock(),
    )


def _displayed_popup(close_side_effect=None):
    popup = Mock()
    popup.is_displayed.return_value = True
    if close_side_effect is not None:
        popup.find_elements.side_effect = close_side_effect
    else:
        popup.find_elements.return_value = []
    return popup


# --- bare except: in _check_and_handle_inline_popups -------------------

def test_ctrl_c_while_finding_popups_propagates():
    driver = Mock()
    driver.find_elements.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        make_dm(driver)._check_and_handle_inline_popups()


def test_ctrl_c_while_finding_close_button_propagates():
    driver = Mock()
    driver.find_elements.return_value = [_displayed_popup(KeyboardInterrupt)]
    with pytest.raises(KeyboardInterrupt):
        make_dm(driver)._check_and_handle_inline_popups()


def test_ctrl_c_while_hiding_popup_propagates():
    driver = Mock()
    driver.find_elements.return_value = [_displayed_popup()]
    driver.execute_script.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        make_dm(driver)._check_and_handle_inline_popups()


def test_ordinary_errors_still_swallowed():
    driver = Mock()
    driver.find_elements.return_value = [_displayed_popup(RuntimeError("stale"))]
    driver.execute_script.side_effect = RuntimeError("detached")
    make_dm(driver)._check_and_handle_inline_popups()  # no raise


# --- one unreadable partial hides all partials -------------------------

def test_unreadable_partial_does_not_hide_others(tmp_path, monkeypatch):
    (tmp_path / "gone.crdownload").write_bytes(b"x")
    (tmp_path / "growing.crdownload").write_bytes(b"12345")
    real_stat = pathlib.Path.stat

    def stat(self, *args, **kwargs):
        if self.name == "gone.crdownload":
            raise FileNotFoundError(self)
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "stat", stat)
    partials = make_dm()._check_for_in_progress_downloads(tmp_path, set())
    assert partials == {"growing.crdownload": 5}


def test_unlistable_folder_returns_no_partials(tmp_path):
    assert make_dm()._check_for_in_progress_downloads(tmp_path / "missing", set()) == {}


# --- readiness warning prints a raw float ------------------------------

def test_readiness_warning_prints_whole_seconds(caplog):
    dm = make_dm()
    with patch("packages.download_management.download_manager.WebDriverWait") as wait:
        wait.return_value.until.side_effect = TimeoutException()
        with caplog.at_level(logging.WARNING):
            assert dm._wait_for_download_readiness("Bass", max_wait=29.899556708987802) is False
    assert "within 30s for Bass" in caplog.text
    assert "29.89" not in caplog.text
