"""Phase 4 step 1, Task 4: stale download dialog (F16), adjust_key's result
(F14), solo checks on the modern mixer markup (F20), and a solo check that
can't read the other solo buttons (F26)."""

from unittest.mock import Mock, patch

from packages.configuration.selectors import DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR
from packages.download_management.download_manager import DownloadManager
from packages.track_management.track_manager import TrackManager

URL = "https://example.com/song"


def make_dm(driver=None):
    return DownloadManager(
        driver=driver or Mock(), wait=Mock(), progress_tracker=Mock(),
        file_manager=Mock(), chrome_manager=Mock(), stats_reporter=Mock(),
    )


# --- F16: a dialog still open from the previous track ------------------

def _driver_with_overlay(lookups):
    """find_elements for the open-overlay selector returns the next item of
    `lookups` (the last one repeats)."""
    seq = list(lookups)
    driver = Mock()

    def find_elements(by, sel):
        if sel == DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR:
            return seq.pop(0) if len(seq) > 1 else seq[0]
        return []

    driver.find_elements.side_effect = find_elements
    return driver


def test_stale_dialog_closed_before_click():
    driver = _driver_with_overlay([[Mock()], []])
    dm = make_dm(driver)
    dm._check_and_handle_inline_popups = Mock()
    button = Mock(text="Download")
    button.get_attribute.return_value = ""
    with patch("packages.download_management.download_manager.js_click_with_scroll",
               return_value=True) as click, \
         patch("packages.download_management.download_manager.WebDriverWait"):
        dm._execute_download_click(button)
    dm._check_and_handle_inline_popups.assert_called_once()
    click.assert_called_once()


def test_stale_dialog_that_wont_close_fails_track(tmp_path):
    driver = _driver_with_overlay([[Mock()]])
    dm = make_dm(driver)
    dm._check_and_handle_inline_popups = Mock()
    dm.file_manager.setup_song_folder.return_value = tmp_path
    button = Mock(text="Download")
    button.get_attribute.return_value = ""
    dm._navigate_and_find_download_button = Mock(return_value=button)
    dm._validate_pre_download_requirements = Mock(return_value=True)
    with patch("packages.download_management.download_manager.js_click_with_scroll",
               return_value=True) as click, \
         patch("packages.download_management.download_manager.time.sleep"):
        ok = dm.download_current_mix(URL, "Bass", song_folder="Song", track_index=1,
                                     song_name="Song", song_track_names=["Bass"])
    assert ok is False
    click.assert_not_called()
    calls = dm.stats_reporter.record_track_completion.call_args_list
    assert len(calls) == 1
    assert calls[0].kwargs["error_message"] == "DOWNLOAD_DIALOG_STILL_OPEN"


# --- F14: adjust_key reports a key it couldn't confirm -----------------

def _key_page(start, final):
    """A page whose first key read gives `start`; the final read gives
    `final` (an int) or raises (final=None)."""
    up, down = Mock(), Mock()
    up.get_attribute.return_value = "mixer.changePitch(mixer.pitch + 1)"
    down.get_attribute.return_value = "mixer.changePitch(mixer.pitch - 1)"
    first = Mock(text=str(start))
    last = Mock(text=str(final))
    container = Mock()

    def find_element(by, xpath):
        if "pitch__label" in xpath:  # the final read's XPath
            if final is None:
                raise ValueError("unreadable")
            return last
        return first

    container.find_element.side_effect = find_element
    driver = Mock(current_url=URL)
    driver.find_element.return_value = container
    driver.find_elements.return_value = [up, down]
    return driver


def test_adjust_key_false_on_mismatch():
    with patch("packages.track_management.track_manager.time.sleep"):
        assert TrackManager(_key_page(0, 1), Mock()).adjust_key(URL, 2) is False


def test_adjust_key_false_when_unreadable():
    with patch("packages.track_management.track_manager.time.sleep"):
        assert TrackManager(_key_page(0, None), Mock()).adjust_key(URL, 2) is False


def test_adjust_key_true_when_confirmed():
    with patch("packages.track_management.track_manager.time.sleep"):
        assert TrackManager(_key_page(0, 2), Mock()).adjust_key(URL, 2) is True


# --- F20: solo checks find the track on the modern markup ---------------

def _modern_driver(active=True):
    solo = Mock()
    solo.get_attribute.side_effect = lambda a: "track__solo is-active" if a == "class" else ""
    caption = Mock(text="Bass")
    track = Mock()

    def track_find_element(by, sel):
        if "solo" in sel:
            return solo
        if ".custom__mixer-track-caption-name" in sel:
            return caption
        raise Exception(f"no element for {sel}")

    track.find_element.side_effect = track_find_element
    track.get_attribute.return_value = "2"
    solo.find_element.return_value = track  # ancestor lookup

    driver = Mock()

    def find_elements(by, sel):
        if ".custom__mixer-track-line[data-index='2']" in sel:
            return [track]
        if sel == "button.track__solo":
            return [solo]
        return []

    driver.find_elements.side_effect = find_elements
    return driver


def test_solo_check_uses_modern_markup():
    driver = _modern_driver()
    with patch("packages.download_management.download_manager.is_solo_button_active",
               return_value=True), \
         patch("packages.track_management.track_manager.is_solo_button_active",
               return_value=True):
        assert make_dm(driver)._verify_track_selection_state("Bass", 2) is True
        assert TrackManager(driver, Mock())._is_solo_button_active_for_index(2) is True


# --- F26: can't read the other solo buttons → the check fails -----------

def test_other_solo_read_error_fails_check():
    driver = _modern_driver()
    base = driver.find_elements.side_effect

    def find_elements(by, sel):
        if sel == "button.track__solo":
            raise RuntimeError("stale")
        return base(by, sel)

    driver.find_elements.side_effect = find_elements
    with patch("packages.download_management.download_manager.is_solo_button_active",
               return_value=True):
        assert make_dm(driver)._verify_track_selection_state("Bass", 2) is False


# --- gate 2 I2: give a closing dialog time to go --------------------------

def test_stale_dialog_that_closes_slowly_is_not_a_failure():
    # Still "open" on the first two checks after the close click, then gone.
    driver = _driver_with_overlay([[Mock()], [Mock()], [Mock()], []])
    dm = make_dm(driver)
    dm._check_and_handle_inline_popups = Mock()
    button = Mock(text="Download")
    button.get_attribute.return_value = ""
    with patch("packages.download_management.download_manager.js_click_with_scroll",
               return_value=True) as click, \
         patch("packages.download_management.download_manager.time.sleep"):
        dm._execute_download_click(button)
    click.assert_called_once()
