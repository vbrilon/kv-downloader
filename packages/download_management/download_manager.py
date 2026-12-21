"""Download management for karaoke automation - orchestration, monitoring, and completion"""

import logging
import string
import threading
import time

from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchElementException,
    NoSuchWindowException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from ..configuration.config import (
    BROWSER_FILE_START_LIMIT,
    BROWSER_LATE_FILE_WAIT,
    BROWSER_STALL_LIMIT,
    BROWSER_TRANSFER_LIMIT,
    DOWNLOAD_CHECK_INTERVAL,
    LOG_INTERVAL_SECONDS,
    RETRY_VERIFICATION_DELAY,
    WEBDRIVER_DEFAULT_TIMEOUT,
    WEBDRIVER_SHORT_TIMEOUT,
)
from ..configuration.selectors import (
    DOWNLOAD_BUTTON_SELECTORS,
    TRACK_CAPTION_SELECTOR,
    TRACK_ELEMENT_SELECTOR,
)
from ..track_management.track_manager import _build_indexed_track_selector
from ..utils import (
    ACTIVE_SOLO_CLASS_TOKENS,
    is_solo_button_active,
    js_click_with_scroll,
)
from ..utils.track_files import is_usable_track
from .direct_api.direct_downloader import (
    identify_track_name,
    normalize_label,
    parse_download_filename,
)

# How long a dialog left open by the previous track gets to close after the
# close click: 12 checks, 0.25 s apart (~3 s).
STALE_DIALOG_CLOSE_CHECKS = 12
STALE_DIALOG_CLOSE_INTERVAL = 0.25


def browser_try_deadline(click_at, last_growth_at):
    """The clock time after which a browser try gives up: the file-start
    limit plus the late-file wait, extended while a partial keeps growing
    (to its last growth plus the stall limit), never past the transfer
    cap."""
    base = click_at + BROWSER_FILE_START_LIMIT + BROWSER_LATE_FILE_WAIT
    if last_growth_at is None:
        return base
    return min(click_at + BROWSER_TRANSFER_LIMIT,
               max(base, last_growth_at + BROWSER_STALL_LIMIT))


def classify_download(fname, track_name, names, key):
    """Decide whether a downloaded file is the track being downloaded.

    Returns `(cls, detail)`: `"match"` (the site's filename names
    `track_name` at `key`), `"other"` (it names another track of the song;
    detail is that track's name) or `"unidentified"` (no site label, a label
    naming no track or several, or the wrong key suffix; detail says which).
    The filename proves which track was requested, not what audio was
    rendered. Format: docs/site-flow/download-filename-format.md.

    `names` is the song's track names, sanitized like `track_name`. Without
    it (or without `track_name` in it) only an exact folded match counts:
    containment in a one-name list would accept `(Bass_…)` as `Synth Bass`.
    """
    parsed = parse_download_filename(fname)
    if parsed is None:
        return "unidentified", "no site track name"
    label, file_key = parsed

    if names and track_name in names:
        pos = identify_track_name(label, names)
        if pos is None:
            folded = normalize_label(label)
            hits = sum(1 for n in names if folded and folded in normalize_label(n))
            what = "names several tracks" if hits > 1 else "names no track"
            return "unidentified", f"label '{label}' {what}"
        if pos != names.index(track_name):
            return "other", names[pos]
    else:
        if normalize_label(label) != normalize_label(track_name):
            return "unidentified", f"label '{label}' is not '{track_name}'"

    if file_key != key:
        return "unidentified", f"key suffix {file_key:+d}, expected {key:+d}"
    return "match", ""


# Click recorder (docs/known-issues.md, "First browser download click can get
# no dialog"): did a click that got no dialog reach `mixer.getMix` and send
# the request that starts the server's render (`editMix` → basket.php)?
# Installed before each click; records click events, getMix/editMix calls and
# the page's XHR/fetch requests, by path only (no query string; another host
# is named), as ms after the install. Each request gets an id within its
# click's record; a reply to a request sent under an earlier record is noted
# as `stale-…`, so it can't pass for this click's reply. Every recording
# step swallows its own errors, so the page's own code always runs. Evidence
# only: nothing decides on it.
CLICK_RECORDER_JS = """
(function () {
  const now = () => Math.round(performance.now());
  const hide = function (obj, key, value) {
    Object.defineProperty(obj, key, {value: value, enumerable: false, writable: true, configurable: true});
  };
  if (!window.__kvNote) {
    hide(window, '__kvNote', function (kind, data, sentUnder) {
      try {
        const rec = window.__kvClickRecord;
        if (!rec) return;
        if (sentUnder && sentUnder !== rec) kind = 'stale-' + kind;
        rec.events.push(Object.assign({kind: kind, t: now() - rec.t0}, data || {}));
      } catch (e) {}
    });
    const note = window.__kvNote;
    const nextId = function () {
      try { const rec = window.__kvClickRecord; return rec ? ++rec.lastId : 0; } catch (e) { return 0; }
    };
    const pathOf = function (u) {
      try {
        const url = new URL(String(u), location.href);
        if (url.protocol !== 'http:' && url.protocol !== 'https:') return '(' + url.protocol.replace(':', '') + ')';
        const path = url.pathname.slice(0, 100);
        return url.host === location.host ? path : url.host + path;
      } catch (e) { return '?'; }
    };
    document.addEventListener('click', function (ev) {
      note('click', {target: ev.target && ev.target.tagName, trusted: ev.isTrusted});
    }, true);
    const open = XMLHttpRequest.prototype.open;
    const send = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (method, url) {
      try { hide(this, '__kv', {method: String(method).toUpperCase(), path: pathOf(url)}); } catch (e) {}
      return open.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function () {
      try {
        const info = this.__kv || {};
        const xhr = this;
        const sentUnder = window.__kvClickRecord;
        const id = nextId();
        note('xhr', {method: info.method, path: info.path, id: id});
        ['load', 'error', 'abort', 'timeout'].forEach(function (ev) {
          xhr.addEventListener(ev, function () {
            note('xhr-done', {path: info.path, id: id, status: ev === 'load' ? xhr.status : ev}, sentUnder);
          });
        });
      } catch (e) {}
      return send.apply(this, arguments);
    };
    if (window.fetch) {
      const realFetch = window.fetch;
      window.fetch = function (input) {
        let path = '?', id = 0, sentUnder = null;
        try {
          path = pathOf(input && input.url ? input.url : input);
          sentUnder = window.__kvClickRecord;
          id = nextId();
          note('fetch', {path: path, id: id});
        } catch (e) {}
        const result = realFetch.apply(this, arguments);
        try {
          result.then(function (r) { note('fetch-done', {path: path, id: id, status: r.status}, sentUnder); },
                      function () { note('fetch-done', {path: path, id: id, status: 'error'}, sentUnder); });
        } catch (e) {}
        return result;
      };
    }
  }
  const mixer = window.mixer;
  if (mixer) {
    ['getMix', 'editMix'].forEach(function (name) {
      try {
        const real = mixer[name];
        if (typeof real === 'function' && !real.__kv) {
          const wrapped = function () {
            try { window.__kvNote(name); } catch (e) {}
            return real.apply(this, arguments);
          };
          hide(wrapped, '__kv', true);
          hide(mixer, name, wrapped);
        }
      } catch (e) {}
    });
  }
  hide(window, '__kvClickRecord', {t0: now(), events: [], lastId: 0});
  return true;
})();
"""

CLICK_RECORD_READ_JS = "return window.__kvClickRecord || null;"


def summarize_click_record(record):
    """One log line for a click record (CLICK_RECORDER_JS): each event with
    its ms after the install. Requests are `#id`; one with no reply is
    `pending`, and a `stale reply` is an earlier click's request answering.
    Paths only: anything from a `?` on is dropped."""
    if not isinstance(record, dict):
        return "no record (recorder not installed)"
    events = sorted(record.get("events") or [], key=lambda e: e.get("t", 0))
    if not events:
        return "nothing recorded: no click event, no getMix, no request"

    def path(e):
        return str(e.get("path") or "?").split("?", 1)[0]

    parts, replied = [], set()
    for e in events:
        kind, t = e.get("kind"), e.get("t")
        if kind == "click":
            trusted = "" if e.get("trusted") else " (untrusted)"
            parts.append(f"click {e.get('target') or '?'}{trusted} +{t} ms")
        elif kind in ("xhr", "fetch"):
            method = f" {e['method']}" if e.get("method") else ""
            parts.append(f"{kind.upper()}{method} {path(e)} #{e.get('id')} +{t} ms")
        elif kind in ("xhr-done", "fetch-done"):
            replied.add(e.get("id"))
            parts.append(f"#{e.get('id')} → {e.get('status')} +{t} ms")
        elif kind in ("stale-xhr-done", "stale-fetch-done"):
            parts.append(f"stale reply {path(e)} #{e.get('id')} → {e.get('status')} "
                         f"+{t} ms (an earlier click's request)")
        else:
            parts.append(f"{kind} +{t} ms")
    for e in events:
        if e.get("kind") in ("xhr", "fetch") and e.get("id") not in replied:
            parts.append(f"#{e.get('id')} → pending")
    return ", ".join(parts)


class DownloadManager:
    """Handles download orchestration, monitoring, and completion detection"""
    
    def __init__(self, 
                 driver, 
                 wait,
                 progress_tracker,
                 file_manager,
                 chrome_manager,
                 stats_reporter):
        """`progress_tracker` is a ProgressTracker or None (progress display
        off); the others are FileManager, ChromeManager and StatsReporter."""
        self.driver = driver
        self.wait = wait
        self.progress_tracker = progress_tracker
        self.file_manager = file_manager
        self.chrome_manager = chrome_manager
        self.stats_reporter = stats_reporter
        self._clock = time.monotonic  # tests replace it

    def _setup_download_context(self, song_url, track_name, song_folder, track_index, song_name=None):
        """Setup download context and update progress tracking
        
        Args:
            song_url (str): URL of the song page
            track_name (str): Name for the downloaded file  
            song_folder (str): Song folder name (will be created if None)
            track_index (int): Track index for progress tracking
            
        Returns:
            tuple: (song_folder, song_name, track_index)
        """
        # Extract or create song folder name
        if not song_folder:
            song_folder = self.extract_song_folder_name(song_url)
        
        logging.info(f"Downloading current mix: {track_name} to folder: {song_folder}")
        
        # Stats know the song by its name; the folder can differ (a key
        # suffix, fix 4). Callers that pass no name use the folder.
        song_name = song_name or song_folder
        
        if track_index is not None and self.progress_tracker is not None:
            logging.debug(f"Updating progress for track {track_index}: {track_name}")
            self.progress_tracker.update_track_status(track_index, 'downloading')
                
        return song_folder, song_name, track_index

    def _setup_file_management(self, song_folder):
        """Setup file management and configure Chrome download path

        Args:
            song_folder (str): Name of the song folder

        Returns:
            Path: Configured song path
        """
        # Create song-specific folder and update download path
        song_path = self.file_manager.setup_song_folder(song_folder)
        
        # Update Chrome download directory to song folder BEFORE clicking download
        try:
            self.chrome_manager.set_download_path(song_path.absolute())
            logging.info(f"✅ Updated Chrome download path to: {song_path}")
        except Exception as e:
            logging.warning(f"⚠️ Could not update Chrome download path: {e}")
        
        return song_path

    def _find_download_button(self):
        """Find and validate the download button on the current page
        
        Returns:
            WebElement or None: The download button if found and usable, None otherwise
        """
        # Find the download button using centralized selectors
        logging.debug(f"Searching for download button with {len(DOWNLOAD_BUTTON_SELECTORS)} selectors")
        download_button = None
        for i, selector in enumerate(DOWNLOAD_BUTTON_SELECTORS):
            try:
                logging.debug(f"Trying download selector {i+1}/{len(DOWNLOAD_BUTTON_SELECTORS)}: {selector}")
                if selector.startswith("//"):
                    # Wait for presence with XPath
                    download_button = WebDriverWait(self.driver, WEBDRIVER_SHORT_TIMEOUT).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                else:
                    # Wait for presence with CSS
                    download_button = WebDriverWait(self.driver, WEBDRIVER_SHORT_TIMEOUT).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, selector))
                    )
                
                if download_button and download_button.is_displayed() and download_button.is_enabled():
                    logging.info(f"Found download button with selector: {selector}")
                    logging.debug(f"Download button displayed: {download_button.is_displayed()}, enabled: {download_button.is_enabled()}")
                    break
                else:
                    logging.debug(f"Download button found but not usable (displayed: {download_button.is_displayed()}, enabled: {download_button.is_enabled()})")
                    download_button = None
            except Exception as e:
                logging.debug(f"Selector {selector} failed: {e}")
                continue
        
        if not download_button:
            # Debug: show available download-related elements
            logging.debug("Available download-related elements on page:")
            try:
                all_links = self.driver.find_elements(By.TAG_NAME, "a")
                download_links = [link for link in all_links if 'download' in link.get_attribute('class').lower() or 'download' in link.text.lower()]
                for link in download_links[:5]:  # Show first 5 matches
                    logging.debug(f"  - {link.tag_name} class='{link.get_attribute('class')}' text='{link.text[:30]}'")
            except (Exception, AttributeError, WebDriverException) as e:
                logging.debug(f"Could not analyze download links: {e}")
                pass
        
        return download_button

    def _execute_download_click(self, download_button):
        """Click the download button, then wait for the readiness modal to populate.

        Verified 2026-05-08 on the live site: clicking `a.custom__song-download`
        fires `mixer.getMix();return false;` which triggers ~14s of server-side
        mix generation. When generation completes, the modal's __overlay sibling
        gets the `is-open` class and the modal__content is populated.

        We wait for that activation signal directly. Replaces the previous code
        that polled `len(driver.window_handles)` and `page_source.lower()` for
        text like "generating"/"preparing" — both with full timeouts that always
        expired since (a) no new window opens on this site, (b) page_source is
        an expensive full-DOM serialization.
        """
        from ..configuration.selectors import DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR

        button_text = download_button.text.strip()
        button_onclick = download_button.get_attribute('onclick') or ''
        logging.info(f"Download button text: '{button_text}'")
        if button_onclick:
            logging.info(f"Download onclick: {button_onclick[:50]}...")

        # A dialog still open from the previous track would satisfy this
        # track's readiness check at once (F16): close it first.
        if self.driver.find_elements(By.CSS_SELECTOR, DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR):
            logging.info("Closing a download dialog left open by the previous track")
            self._check_and_handle_inline_popups()
            # The site may drop `is-open` a moment after the close click.
            for _ in range(STALE_DIALOG_CLOSE_CHECKS):
                if not self.driver.find_elements(By.CSS_SELECTOR, DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR):
                    break
                time.sleep(STALE_DIALOG_CLOSE_INTERVAL)
            else:
                logging.error("❌ The previous download dialog is still open; not clicking download")
                raise Exception("DOWNLOAD_DIALOG_STILL_OPEN")

        self._install_click_recorder()
        logging.info("Clicking download button...")
        if not js_click_with_scroll(self.driver, download_button, "download button"):
            raise Exception("DOWNLOAD_BUTTON_CLICK_FAILED")
        click_at = self._clock()

        # Server mix-generation runs ~14s typical; allow generous timeout.
        # When it completes, .modal__overlay.is-open is the deterministic signal.
        try:
            WebDriverWait(self.driver, 30).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR)
                )
            )
            logging.debug("✅ Download modal overlay opened")
            self._log_click_record("dialog opened")
        except TimeoutException:
            logging.warning(
                "⚠️ Download modal overlay did not open within 30s — "
                "proceeding to file-system monitoring anyway"
            )
            self._log_click_record("no dialog")
            self._log_no_dialog_state()

        # Note: we deliberately do NOT close the modal here. The next phase
        # (`_wait_for_download_readiness` in `_monitor_download_progress`) needs
        # to read the readiness text from the populated modal. Closing first was
        # the bug that made the previous code fall back to page_source polling.
        return click_at

    def download_current_mix(self, song_url, track_name="current_mix", song_folder=None, key_adjustment=0, track_index=None, song_name=None, song_track_names=None):
        """Download the current track mix (after soloing)

        Args:
            song_url (str): URL of the song page
            track_name (str): Name for the downloaded file
            song_folder (str): Optional specific folder name for the song
            key_adjustment (int): Key adjustment applied to the track (-12 to +12)
            track_index (int): Optional track index for progress tracking
            song_name (str): Song name for stats (defaults to the folder name)
            song_track_names (list): The song's track names, sanitized like
                track_name; a downloaded file is accepted only when its site
                label names track_name among them (classify_download)
        """
        gate = {'names': list(song_track_names or []),
                'expected_key': key_adjustment or 0}
        # Setup download context and progress tracking
        song_folder, song_name, track_index = self._setup_download_context(
            song_url, track_name, song_folder, track_index, song_name=song_name)
        
        # Setup file management and download paths
        song_path = self._setup_file_management(song_folder)
        
        try:
            # Navigate to song page and find download button
            download_button = self._navigate_and_find_download_button(song_url)
            
            # Perform pre-download validation checks
            if not self._validate_pre_download_requirements(track_name, track_index, song_name):
                return False
            
            # Snapshot the folder before the click: only files that arrive
            # after it can be this click's download.
            initial_files = self._get_initial_file_snapshot(song_path)

            # Execute download action
            click_at = self._execute_download_action(download_button, track_index)

            # Monitor download completion
            if not self._monitor_download_completion(song_path, track_name, track_index, song_name,
                                                     initial_files=initial_files, gate=gate,
                                                     click_at=click_at):
                return False
            
            return True

        except (InvalidSessionIdException, NoSuchWindowException):
            # Chrome is gone — propagate so callers can distinguish this from
            # a per-track product failure and decide whether to abort.
            raise
        except Exception as e:
            # Handle specific error types
            if str(e) == "SONG_NOT_PURCHASED":
                logging.error(f"❌ SONG NOT PURCHASED: '{track_name}' is not available for download")
                logging.error("   💳 Please purchase this song on Karaoke-Version.com to download it")
                logging.error("   ⏭️  Skipping to next song...")
            elif str(e) == "DOWNLOAD_BUTTON_NOT_FOUND":
                logging.error("Could not find download button - unknown error")
            else:
                logging.error(f"Error downloading mix: {e}")

            # Update progress tracker to failed
            if self.progress_tracker and track_index:
                self.progress_tracker.update_track_status(track_index, 'failed')

            # Record failure in stats
            self.stats_reporter.record_track_completion(song_name, track_name, success=False,
                                                       error_message=str(e))

            return False
    
    _NO_DIALOG_PROBE = """
        const content = document.querySelector(arguments[1]);
        return {
            readyState: document.readyState,
            mixer: typeof window.mixer,
            getMix: typeof (window.mixer && window.mixer.getMix),
            msSinceLoad: Math.round(performance.now()),
            path: location.pathname,
            openOverlays: document.querySelectorAll(arguments[0]).length,
            modalText: content ? content.textContent.replace(/\\s+/g, ' ').trim().slice(0, 200) : null,
        };
    """

    def _install_click_recorder(self):
        """Install CLICK_RECORDER_JS before a download click. A failure is
        logged at debug level and never stops the click."""
        try:
            self.driver.execute_script(CLICK_RECORDER_JS)
        except Exception as e:
            logging.debug(f"Click recorder not installed: {e}")

    def _log_click_record(self, outcome):
        """Log what the click recorder saw, for good clicks and misses alike:
        the good ones show that it sees the render request."""
        try:
            summary = summarize_click_record(self.driver.execute_script(CLICK_RECORD_READ_JS))
        except Exception as e:
            logging.debug(f"Click record unavailable: {e}")
            summary = "unavailable"
        logging.info(f"🔎 Click record ({outcome}): {summary}")

    def _log_no_dialog_state(self):
        """Evidence for the first-click miss (docs/known-issues.md, "First
        browser download click can get no dialog"): the page's state when a
        click got no dialog. No cookies, no query string."""
        from ..configuration.selectors import (
            DOWNLOAD_MODAL_CONTENT_SELECTOR,
            DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR,
        )
        try:
            state = self.driver.execute_script(
                self._NO_DIALOG_PROBE, DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR,
                DOWNLOAD_MODAL_CONTENT_SELECTOR)
        except Exception as e:
            logging.debug(f"No-dialog page state unavailable: {e}")
            return
        logging.warning(f"🔎 No-dialog page state: {state}")

    def _navigate_and_find_download_button(self, song_url):
        """Navigate to song page and locate download button
        
        Args:
            song_url (str): URL of the song page
            
        Returns:
            download_button: WebElement if found
            
        Raises:
            Exception: If navigation fails or button cannot be found
        """
        # Navigate to song page if needed
        if self.driver.current_url != song_url:
            self.driver.get(song_url)
            # Wait for song page to load and download button to be available
            try:
                WebDriverWait(self.driver, WEBDRIVER_DEFAULT_TIMEOUT).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "a.download"))
                )
            except TimeoutException:
                logging.warning("Timeout waiting for download button to load")
        
        # Find and validate download button
        download_button = self._find_download_button()
        
        if not download_button:
            # Check if this is because the song hasn't been purchased
            purchase_required = self._check_purchase_required()
            if purchase_required:
                raise Exception("SONG_NOT_PURCHASED")
            else:
                raise Exception("DOWNLOAD_BUTTON_NOT_FOUND")
        
        return download_button
    
    def _validate_pre_download_requirements(self, track_name, track_index, song_name):
        """Verify the solo state once before clicking download.

        We used to call this twice ("initial" and "final") with nothing in between,
        which doubled cost and hid no real bug. The single call is sufficient: the
        solo button cannot change state between two adjacent Python statements with
        no DOM interaction.
        """
        if self._verify_track_selection_with_retry(track_name, track_index):
            return True

        logging.error(f"❌ Track selection verification failed for {track_name} - BLOCKING DOWNLOAD")
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'failed')
        self.stats_reporter.record_track_completion(
            song_name, track_name, success=False,
            error_message="Solo verification failed"
        )
        return False
    
    def _execute_download_action(self, download_button, track_index):
        """Execute download click and update progress tracking
        
        Args:
            download_button: WebElement for the download button
            track_index (int): Track index for progress tracking
            
        Returns:
            float: the clock reading right after the click
        """
        click_at = self._execute_download_click(download_button)

        # Update progress tracker to indicate we're waiting for download to start
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'processing')

        return click_at
    
    def _monitor_download_completion(self, song_path, track_name, track_index, song_name, *,
                                     initial_files=None, gate=None, click_at=None):
        """Run the completion monitor for this try and wait for it.

        The monitor is the only wait after the dialog: it detects the start
        and the end of this click's download (only files new since the click
        count, F33) and gives up by browser_try_deadline. Returns True only
        when it saved the track.
        """
        # A shared dict carries the worker's outcome (a timed-out try must
        # not look like success and bypass the retry tier).
        result = {"success": False}
        monitor_thread = self.start_completion_monitoring(
            song_path, track_name, track_index, result, song_name=song_name,
            initial_files=initial_files, gate=gate, click_at=click_at)

        logging.info(f"⏳ Waiting for {track_name} completion monitoring to finish...")
        monitor_thread.join(timeout=BROWSER_TRANSFER_LIMIT + 30)
        if monitor_thread.is_alive():
            logging.error(f"❌ Monitoring for {track_name} did not finish")
            if self.progress_tracker and track_index:
                self.progress_tracker.update_track_status(track_index, 'failed')
            self.stats_reporter.record_track_completion(
                song_name, track_name, success=False,
                error_message="Monitoring did not finish")
            return False
        logging.info(f"✅ Completion monitoring finished for {track_name} (success={result['success']})")
        return result["success"]

    def extract_song_folder_name(self, song_url):
        """Extract song information from URL to create folder name"""
        try:
            # Extract from URL pattern: /custombackingtrack/artist/song.html
            url_parts = song_url.rstrip('/').split('/')
            if len(url_parts) >= 3 and 'custombackingtrack' in url_parts:
                artist_part = url_parts[-2] if len(url_parts) >= 2 else 'unknown_artist'
                song_part = url_parts[-1].replace('.html', '') if len(url_parts) >= 1 else 'unknown_song'
                
                # capwords (not str.title) so contractions like "don't" don't become "Don'T"
                artist = string.capwords(artist_part.replace('-', ' '))
                song = string.capwords(song_part.replace('-', ' '))
                
                folder_name = f"{artist} - {song}"
                return self.sanitize_folder_name(folder_name)
            
            # Fallback: use domain and timestamp
            return f"karaoke_download_{int(time.time())}"
            
        except Exception as e:
            logging.warning(f"Could not extract song info from URL: {e}")
            return f"karaoke_download_{int(time.time())}"
    
    def sanitize_filesystem_name(self, name):
        """Remove invalid filesystem characters (preserve apostrophes)"""
        invalid_chars = '<>:"/\\|?*'  # Removed apostrophe from invalid chars
        for char in invalid_chars:
            name = name.replace(char, '_')
        return name
    
    def sanitize_folder_name(self, folder_name):
        """Clean folder name for filesystem compatibility"""
        folder_name = self.sanitize_filesystem_name(folder_name)
        
        # Limit length and clean up
        folder_name = folder_name[:100].strip()
        if not folder_name:
            folder_name = f"song_{int(time.time())}"
        
        return folder_name
    
    def start_completion_monitoring(self, song_path, track_name, track_index, result=None, song_name=None, *,
                                    initial_files=None, gate=None, click_at=None):
        """Start background monitoring for download completion and file cleanup.

        result: optional dict updated with {'success': bool} reflecting the
        worker's actual outcome. Without it, callers can't distinguish a
        completed download from a started-but-timed-out one.
        """
        if result is None:
            result = {"success": False}
        monitor_thread = threading.Thread(
            target=self._completion_monitor_worker,
            args=(song_path, track_name, track_index, result, song_name),
            kwargs={'initial_files': initial_files, 'gate': gate, 'click_at': click_at},
            daemon=False
        )
        monitor_thread.start()
        logging.info(f"🎆 Started background completion monitoring for {track_name}")
        return monitor_thread

    def _completion_monitor_worker(self, song_path, track_name, track_index, result, song_name=None, *,
                                   initial_files=None, gate=None, click_at=None):
        """Worker function for completion monitoring. Sets result['success']."""
        try:
            context = self._initialize_monitoring_context(
                song_path, track_name, song_name=song_name,
                initial_files=initial_files, gate=gate, click_at=click_at)
            self._monitor_download_progress(context, track_index, result)
        except Exception as e:
            self._handle_monitoring_error(e, song_name or song_path.name, track_name, track_index)
            # result['success'] stays False (default)
    
    def _initialize_monitoring_context(self, song_path, track_name, song_name=None, *,
                                       initial_files=None, gate=None, click_at=None):
        """Initialize monitoring context and parameters.

        initial_files: the folder's audio files before the click (taken by
        download_current_mix); None takes the snapshot here. gate:
        {'names', 'expected_key'} for classify_download; None means no song
        track list (exact name match only), at key 0. click_at: the clock
        reading at the download click; None means now.
        """
        gate = gate or {'names': [], 'expected_key': 0}
        if track_name not in gate['names']:
            logging.warning(f"⚠️ gate has no song track list for '{track_name}': exact name match only")
        if initial_files is None:
            initial_files = self._get_initial_file_snapshot(song_path)
        context = {
            'song_name': song_name or song_path.name,
            'song_path': song_path,
            'track_name': track_name,
            'check_interval': DOWNLOAD_CHECK_INTERVAL,
            'click_at': self._clock() if click_at is None else click_at,
            'last_growth_at': None,
            'partials': {},
            'late_logged': False,
            'next_progress_log': 5,
            'next_idle_log': LOG_INTERVAL_SECONDS,
            'initial_files': set(initial_files),
            'names': list(gate['names']),
            'expected_key': gate['expected_key'],
            'warned': set(),
            'seen': set(),
        }
        
        logging.info(f"🔍 Starting completion monitoring for {track_name}")
        logging.info(f"📂 Initial files in folder: {len(context['initial_files'])}")
        
        return context
    
    def _list_audio_files(self, song_path):
        """The song folder's audio files, listed directly (never cached: a
        listing must see the previous track's rename)."""
        try:
            return [p for p in song_path.iterdir()
                    if p.is_file() and self.file_manager._is_audio_file(p.name.lower())]
        except FileNotFoundError:
            return []

    def _get_initial_file_snapshot(self, song_path):
        """Names of the audio files and partial downloads in the song folder
        right now."""
        names = {p.name for p in self._list_audio_files(song_path)}
        return names | set(self._check_for_in_progress_downloads(song_path, set()))
    
    def _wait_for_download_readiness(self, track_name, max_wait=60):
        """Wait for the readiness text to appear inside the populated modal.

        Reads modal element text only — does NOT read page_source. The earlier
        version polled the entire DOM serialization on every tick across all
        windows; this version waits for the modal__overlay.is-open class
        (verified 2026-05-08 to be the deterministic activation signal) and
        then reads modal__content text.

        Returns True if readiness detected, False on timeout.
        """
        from ..configuration.selectors import (
            DOWNLOAD_MODAL_CONTENT_SELECTOR,
            DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR,
        )

        primary_pattern = "you can also click on the link below to manually begin your download:"
        fallback_patterns = (
            "your download will begin in a moment",
            "download will begin",
            "download is ready",
            "click here to download",
            "download starting",
        )

        def readiness_in_modal(_driver):
            try:
                # Step 1: is the modal active at all?
                overlays = _driver.find_elements(
                    By.CSS_SELECTOR, DOWNLOAD_MODAL_OVERLAY_OPEN_SELECTOR
                )
                if not overlays:
                    return False
                # Step 2: read the populated content's text
                contents = _driver.find_elements(By.CSS_SELECTOR, DOWNLOAD_MODAL_CONTENT_SELECTOR)
                for c in contents:
                    text = (c.text or "").lower()
                    if primary_pattern in text:
                        return "primary"
                    for pat in fallback_patterns:
                        if pat in text:
                            return pat
            except Exception:
                pass
            return False

        try:
            matched = WebDriverWait(self.driver, max_wait, poll_frequency=0.5).until(readiness_in_modal)
            logging.info(f"🎉 Download readiness ({matched}) detected for {track_name}")
            return True
        except TimeoutException:
            logging.warning(f"⚠️ Download readiness not detected within {max_wait:.0f}s for {track_name}")
            return False
    
    def _monitor_download_progress(self, context, track_index, result=None):
        """Watch the song folder for this click's download until
        browser_try_deadline. Sets result['success'] = True when the track is
        saved; otherwise the failure is recorded once and it stays False (so
        the caller can route through the retry tier).
        """
        track = context['track_name']
        click_at = context['click_at']
        readiness_left = max(0, click_at + BROWSER_FILE_START_LIMIT - self._clock())
        if self._wait_for_download_readiness(track, max_wait=readiness_left):
            logging.info(f"✅ Download ready signal detected for {track}")
            # Close the modal only now: its text was needed first.
            self._check_and_handle_inline_popups()
        else:
            logging.warning(f"⚠️ Download readiness not detected for {track}, watching the folder")

        while True:
            now = self._clock()
            self._track_partial_growth(context, now)
            accepted, unidentified = self._check_for_new_downloads(context)
            if accepted:
                self._log_accepted(accepted, context, now)
                ok = self._handle_completed_download(accepted, context, track_index)
                if result is not None:
                    result["success"] = ok is True
                return
            if unidentified:
                self._fail_unidentified(unidentified[0], context, track_index)
                return
            if now >= browser_try_deadline(click_at, context['last_growth_at']):
                break

            if (context['last_growth_at'] is None and not context['late_logged']
                    and now >= click_at + BROWSER_FILE_START_LIMIT):
                context['late_logged'] = True
                logging.warning(
                    f"⏳ No file for {track} {BROWSER_FILE_START_LIMIT} s after the click; "
                    f"waiting up to {BROWSER_LATE_FILE_WAIT} s more for a late file "
                    f"before the next click")

            if context['partials']:
                elapsed = int(now - click_at)
                if elapsed >= context['next_progress_log']:
                    context['next_progress_log'] = elapsed + 5
                    logging.info(f"   📊 Download in progress for {track} ({elapsed} s after the click)")

            self._wait_for_check_interval(context['check_interval'])

        # What became of the click's requests by now: a reply after the
        # 30 s read (or none) says whether a render was in flight.
        self._log_click_record("end of failed try")
        self._handle_timeout(track, track_index, context['song_name'],
                             "No download file" if context['last_growth_at'] is None
                             else "Download incomplete")

    def _track_partial_growth(self, context, now):
        """Read this click's partial downloads; a new name or a larger size
        is growth."""
        partials = self._check_for_in_progress_downloads(context['song_path'],
                                                         context['initial_files'])
        previous = context['partials']
        if any(name not in previous or size > previous[name]
               for name, size in partials.items()):
            context['last_growth_at'] = now
        context['partials'] = partials

    def _log_accepted(self, accepted, context, now):
        """Say when the accepted file arrived, and whether it was late."""
        elapsed = int(now - context['click_at'])
        try:
            age = f", written {int(time.time() - accepted.stat().st_mtime)} s ago"
        except OSError:
            age = ""
        if context['late_logged']:
            logging.info(f"✅ Late file for {context['track_name']}, {elapsed} s after the click{age}")
        else:
            logging.info(f"✅ File for {context['track_name']}, {elapsed} s after the click{age}")

    def _wait_for_check_interval(self, check_interval):
        """Wait for the specified check interval"""
        try:
            WebDriverWait(self.driver, check_interval).until(
                lambda driver: False  # Always timeout to create the delay
            )
        except TimeoutException:
            pass  # Expected timeout for delay
    
    def _check_for_in_progress_downloads(self, song_path, initial_files):
        """Partial downloads (.crdownload) not in `initial_files`: name → size."""
        partials = {}
        try:
            entries = list(song_path.iterdir())
        except OSError as e:
            logging.debug(f"Error checking for in-progress downloads: {e}")
            return partials
        for file_path in entries:
            if file_path.suffix != '.crdownload' or file_path.name in initial_files:
                continue
            # One partial renamed or removed mid-scan must not hide the others.
            try:
                if file_path.is_file():
                    partials[file_path.name] = file_path.stat().st_size
            except OSError as e:
                logging.debug(f"Could not read in-progress download {file_path.name}: {e}")
        return partials
    
    def _check_for_new_downloads(self, context):
        """Classify the files new since the pre-click snapshot.

        Returns (accepted, unidentified): the newest file whose site label
        names this track (or None), and the files with no usable label
        (classify_download). Files naming another track are left in place
        with one WARNING each.
        """
        elapsed = int(self._clock() - context['click_at'])
        logging.debug(f"🔍 Checking for NEW downloads in {context['song_path']} ({elapsed} s after the click)")
        new_files = self._find_new_completed_files(
            context['song_path'], context['track_name'], context['initial_files']
        )
        for path in new_files:
            if path.name not in context['seen']:
                context['seen'].add(path.name)
                logging.info(f"✅ Found NEW completed download: {path.name}")
        current = context['track_name']
        matches, unidentified = [], []
        for path in new_files:
            cls, detail = classify_download(path.name, current, context['names'],
                                            context['expected_key'])
            if cls == "match":
                matches.append(path)
            elif cls == "other":
                self._warn_once(context, path.name,
                                f"⚠️ {path.name} is '{detail}', not '{current}': leaving it in place")
            else:
                unidentified.append((path, detail))

        accepted = None
        if matches:
            accepted = max(matches, key=lambda p: p.stat().st_mtime)
            for path in matches:
                if path != accepted:
                    self._warn_once(context, path.name,
                                    f"⚠️ {path.name} is a second download of '{current}': leaving it in place")
            for path, detail in unidentified:
                self._warn_once(context, path.name,
                                f"❌ {path.name}: {detail}; leaving it in place", level=logging.ERROR)
            unidentified = []

        if not new_files and elapsed >= context['next_idle_log']:
            context['next_idle_log'] = elapsed + LOG_INTERVAL_SECONDS
            logging.info(f"   No new completed files found yet ({elapsed} s after the click)")

        return accepted, unidentified

    def _warn_once(self, context, name, message, level=logging.WARNING):
        """Log `message` once per file per track."""
        if name not in context['warned']:
            context['warned'].add(name)
            logging.log(level, message)

    def _fail_unidentified(self, unidentified, context, track_index):
        """Fail the track: a new file arrived that the gate can't identify."""
        path, detail = unidentified
        logging.error(f"❌ {path.name} has no usable site track name ({detail}): "
                      f"not saving it as '{context['track_name']}'")
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'failed')
        self.stats_reporter.record_track_completion(
            context['song_name'], context['track_name'], success=False,
            error_message="Unidentified download file")
    
    def _handle_completed_download(self, accepted, context, track_index):
        """Rename the accepted download to the track's name and check it.

        Returns True only when the file was renamed and the result is a
        usable MP3 (F15, F29); otherwise fails the track and leaves the file
        where it is.
        """
        track_name = context['track_name']
        logging.info(f"🎉 NEW download completed for {track_name}: {accepted.name}")

        files_needing_cleanup = self._identify_files_needing_cleanup([accepted], track_name)
        total_file_size = accepted.stat().st_size
        updated = self._clean_downloaded_files(files_needing_cleanup, track_name)
        renamed = updated.get(accepted, accepted)

        reason = None
        if renamed == accepted:
            reason = "not renamed"
            target = context['song_path'] / f"{track_name}.mp3"
            if target.exists():
                reason += f" ({target.name} already exists)"
        elif not is_usable_track(renamed):
            reason = "not a usable MP3"
        if reason:
            logging.error(f"❌ {renamed.name} for '{track_name}': {reason}; leaving it in place")
            if self.progress_tracker and track_index:
                self.progress_tracker.update_track_status(track_index, 'failed')
            self.stats_reporter.record_track_completion(
                context['song_name'], track_name, success=False,
                error_message="Downloaded file unusable")
            return False

        self._validate_downloaded_files([renamed], track_name)
        self._update_completion_tracking(track_index, context['song_name'], track_name, total_file_size)
        return True

    def _identify_files_needing_cleanup(self, new_completed_files, track_name):
        """The files that still have the site's raw name (any case)."""
        files_needing_cleanup = []
        for file_path in new_completed_files:
            if 'custom_backing_track' in file_path.name.lower():
                files_needing_cleanup.append(file_path)
                logging.info(f"📝 File needs cleanup (Custom_Backing_Track suffix): {file_path.name}")
            else:
                logging.debug(f"📝 File already clean: {file_path.name}")
        return files_needing_cleanup
    
    def _clean_downloaded_files(self, files_needing_cleanup, track_name):
        """Clean filenames for downloaded files and return path mapping"""
        updated_file_paths = {}
        
        for file_path in files_needing_cleanup:
            new_path = self.file_manager.clean_downloaded_filename(file_path, track_name)
            updated_file_paths[file_path] = new_path
        
        if files_needing_cleanup:
            logging.info(f"✅ Cleaned {len(files_needing_cleanup)} files for {track_name}")
        else:
            logging.info(f"✅ All files already clean for {track_name}")
        
        return updated_file_paths
    
    def _validate_downloaded_files(self, new_completed_files, track_name):
        """Log content-validation warnings. Never decides success: the
        accepted file has already passed is_usable_track."""
        validation_warnings = []
        for file_path in new_completed_files:
            try:
                validation_result = self.file_manager.validate_audio_content(file_path, track_name)
                if validation_result['warnings']:
                    validation_warnings.extend(validation_result['warnings'])
                if validation_result['errors']:
                    logging.error(f"❌ Content validation errors for {file_path.name}: {validation_result['errors']}")
            except Exception as e:
                logging.warning(f"⚠️ Could not validate content for {file_path.name}: {e}")
        
        if validation_warnings:
            self._log_validation_warnings(validation_warnings, track_name)
    
    def _log_validation_warnings(self, validation_warnings, track_name):
        """Log validation warnings with summary"""
        logging.warning(f"⚠️ Content validation warnings for {track_name}:")
        for warning in validation_warnings[:3]:  # Limit to first 3 warnings
            logging.warning(f"   - {warning}")
        if len(validation_warnings) > 3:
            logging.warning(f"   ... and {len(validation_warnings) - 3} more warnings")
    
    def _update_completion_tracking(self, track_index, song_name, track_name, total_file_size):
        """Update progress and statistics tracking for completed download"""
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'completed', progress=100)
        
        self.stats_reporter.record_track_completion(song_name, track_name, success=True, 
                                                   file_size=total_file_size)
    
    def _handle_timeout(self, track_name, track_index, song_name, reason):
        """Record a try that reached its deadline (reason: "No download
        file" or "Download incomplete")."""
        logging.warning(f"⚠️ {reason} for {track_name}: giving up on this try")
        
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'failed')
        
        self.stats_reporter.record_track_completion(song_name, track_name, success=False, 
                                                   error_message=reason)
    
    def _handle_monitoring_error(self, error, song_name, track_name, track_index):
        """Handle errors during monitoring process"""
        logging.error(f"Error in completion monitoring for {track_name}: {error}")
        
        if self.progress_tracker and track_index:
            self.progress_tracker.update_track_status(track_index, 'failed')
        
        self.stats_reporter.record_track_completion(song_name, track_name, success=False, 
                                                   error_message=f"Monitoring error: {str(error)}")
    
    def _find_new_completed_files(self, song_path, track_name, initial_files):
        """Audio files in the song folder that were not there before the
        click and have no Chrome `.crdownload` partial beside them.

        Files present before the click are never considered: the snapshot is
        taken before the click, so this click's download is always new.
        """
        found = []
        for path in self._list_audio_files(song_path):
            if path.name in initial_files:
                continue
            if path.with_name(path.name + '.crdownload').exists():
                continue
            found.append(path)
        return found

    def _check_and_handle_inline_popups(self):
        """Check for and handle inline popups that don't create new windows"""
        try:
            # Look for common popup/modal selectors
            popup_selectors = [
                ".modal",
                ".popup",
                ".dialog",
                ".overlay",
                "[class*='popup']",
                "[class*='modal']",
                "[class*='overlay']"
            ]
            
            for selector in popup_selectors:
                try:
                    popup_elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for popup in popup_elements:
                        if popup.is_displayed():
                            logging.info(f"🔍 Found inline popup with selector: {selector}")
                            
                            # Look for close button
                            close_selectors = [
                                "button[class*='close']",
                                ".close",
                                "[aria-label='close']",
                                "[aria-label='Close']",
                            ]
                            
                            closed = False
                            for close_selector in close_selectors:
                                try:
                                    close_buttons = popup.find_elements(By.CSS_SELECTOR, close_selector)
                                    for close_btn in close_buttons:
                                        if close_btn.is_displayed() and close_btn.is_enabled():
                                            close_btn.click()
                                            logging.info(f"✅ Closed inline popup using: {close_selector}")
                                            closed = True
                                            break
                                    if closed:
                                        break
                                except Exception:
                                    continue
                            
                            if not closed:
                                # Try clicking outside the popup
                                try:
                                    self.driver.execute_script("arguments[0].style.display = 'none';", popup)
                                    logging.info("✅ Hid inline popup with JavaScript")
                                except Exception:
                                    logging.debug("Could not hide inline popup")
                
                except Exception:
                    continue
                    
        except Exception as e:
            logging.debug(f"Error checking for inline popups: {e}")
    
    def _check_purchase_required(self):
        """Check if the current page indicates the song needs to be purchased"""
        try:
            # Look for indicators that the song hasn't been purchased
            purchase_indicators = [
                # Look for "Add to Cart" or "Buy" buttons
                "//a[contains(text(), 'Add to cart')]",
                "//button[contains(text(), 'Add to cart')]",
                "//a[contains(text(), 'Buy')]", 
                "//button[contains(text(), 'Buy')]",
                # Look for price indicators
                "//span[contains(@class, 'price')]",
                "//div[contains(@class, 'price')]",
                # Look for "Purchase" or "Add to basket" text
                "//a[contains(text(), 'Purchase')]",
                "//a[contains(text(), 'Add to basket')]",
                "//button[contains(text(), 'Purchase')]"
            ]
            
            for indicator in purchase_indicators:
                try:
                    elements = self.driver.find_elements(By.XPATH, indicator)
                    if elements and any(elem.is_displayed() for elem in elements):
                        logging.debug(f"Found purchase indicator: {indicator}")
                        return True
                except (Exception, NoSuchElementException) as e:
                    logging.debug(f"Purchase indicator check failed: {e}")
                    continue
            
            # Also check for absence of premium content indicators
            # If there are tracks but no download button, it's likely unpurchased
            track_elements = self.driver.find_elements(By.CSS_SELECTOR, ".track")
            if track_elements:
                logging.debug(f"Found {len(track_elements)} tracks but no download button - likely unpurchased")
                return True
            
            return False
            
        except Exception as e:
            logging.debug(f"Error checking purchase status: {e}")
            return False  # Default to False if we can't determine
    
    def _verify_track_selection_with_retry(self, track_name, track_index, max_retries=3):
        """Verify track selection state with retry logic
        
        Args:
            track_name (str): Name of the track that should be isolated
            track_index (str/int): Data-index of the track that should be active
            max_retries (int): Maximum number of retry attempts
            
        Returns:
            bool: True if verification passes, False otherwise
        """
        for attempt in range(max_retries):
            logging.info(f"🔄 Verification attempt {attempt + 1}/{max_retries} for {track_name}")
            
            verification_passed = self._verify_track_selection_state(track_name, track_index)
            
            if verification_passed:
                logging.info(f"✅ Verification passed on attempt {attempt + 1}")
                return True
            
            if attempt < max_retries - 1:  # Don't wait after the last attempt
                logging.warning(f"⚠️ Verification failed, waiting 2s before retry {attempt + 2}...")
                time.sleep(RETRY_VERIFICATION_DELAY)
        
        logging.error(f"❌ All {max_retries} verification attempts failed for {track_name}")
        return False

    def _verify_track_selection_state(self, track_name, track_index):
        """Verify that the correct track is selected/isolated before download
        
        Args:
            track_name (str): Name of the track that should be isolated
            track_index (str/int): Data-index of the track that should be active
            
        Returns:
            bool: True if verification passes, False otherwise
        """
        try:
            logging.info(f"🔍 Verifying track selection state for {track_name} (index {track_index})")
            
            verification_results = {
                'solo_button_active': False,
                'track_element_found': False,
                'other_solos_inactive': True,
                'track_name_match': False
            }
            
            # 1. Check if the specific track's solo button is active
            try:
                track_selector = _build_indexed_track_selector(TRACK_ELEMENT_SELECTOR, track_index)
                track_elements = self.driver.find_elements(By.CSS_SELECTOR, track_selector)
                
                if track_elements:
                    verification_results['track_element_found'] = True
                    track_element = track_elements[0]
                    
                    # Find solo button within this track
                    solo_button = track_element.find_element(By.CSS_SELECTOR, "button.track__solo")
                    
                    # Use the shared solo button detector (single source of truth)
                    is_solo_active = is_solo_button_active(solo_button)
                    
                    if is_solo_active:
                        verification_results['solo_button_active'] = True
                        logging.debug(f"✅ Solo button is active for track {track_index}")
                    else:
                        button_classes = solo_button.get_attribute('class') or ''
                        logging.warning(f"⚠️ Solo button not active for track {track_index} - classes: {button_classes}")
                    
                    # Check track name matches
                    try:
                        caption_element = track_element.find_element(By.CSS_SELECTOR, TRACK_CAPTION_SELECTOR)
                        # ' '.join(...split()) collapses any whitespace (incl. embedded
                        # newlines + leading spaces — e.g. "Intro count\n      Click")
                        # to single spaces. Must match the same normalization
                        # discover_tracks applies, otherwise the track name passed
                        # in (already normalized) won't match the freshly-read DOM text.
                        actual_track_name = ' '.join(caption_element.text.split())

                        # Normalize names for comparison
                        normalized_expected = track_name.lower().replace('_', ' ').replace('-', ' ')
                        normalized_actual = actual_track_name.lower().replace('_', ' ').replace('-', ' ')
                        
                        # Check if names match (allowing for partial matches)
                        if normalized_expected in normalized_actual or normalized_actual in normalized_expected:
                            verification_results['track_name_match'] = True
                            logging.debug(f"✅ Track name matches: expected '{track_name}', actual '{actual_track_name}'")
                        else:
                            logging.warning(f"⚠️ Track name mismatch: expected '{track_name}', actual '{actual_track_name}'")
                    except Exception as e:
                        logging.debug(f"Could not verify track name: {e}")
                        
                else:
                    logging.warning(f"⚠️ Could not find track element with data-index '{track_index}'")
                    
            except Exception as e:
                logging.warning(f"Error checking specific track solo state: {e}")
            
            # 2. Check that no other solo buttons are active (mutual exclusivity)
            try:
                all_solo_buttons = self.driver.find_elements(By.CSS_SELECTOR, "button.track__solo")
                active_count = 0
                other_active_tracks = []
                
                for button in all_solo_buttons:
                    try:
                        # Get parent track element to find data-index
                        parent_track = button.find_element(By.XPATH, "./ancestor::*[contains(@class, 'track')]")
                        button_track_index = parent_track.get_attribute('data-index')
                        class_tokens = set((button.get_attribute('class') or '').lower().split())

                        if class_tokens & ACTIVE_SOLO_CLASS_TOKENS:
                            active_count += 1
                            if button_track_index != str(track_index):
                                other_active_tracks.append(button_track_index)
                    except Exception as e:
                        logging.debug(f"Error checking solo button state: {e}")
                
                if active_count == 1 and not other_active_tracks:
                    logging.debug(f"✅ Exactly one solo button active (track {track_index})")
                elif active_count == 0:
                    logging.warning(f"⚠️ No solo buttons are active (expected track {track_index})")
                    verification_results['other_solos_inactive'] = False
                elif other_active_tracks:
                    logging.warning(f"⚠️ Other tracks also have active solos: {other_active_tracks}")
                    verification_results['other_solos_inactive'] = False
                else:
                    logging.debug(f"Solo button state appears correct ({active_count} active)")
                    
            except Exception as e:
                # Can't tell whether another track is soloed: fail closed (F26).
                logging.warning(f"Error checking other solo buttons: {e}")
                verification_results['other_solos_inactive'] = False

            # Calculate overall verification score
            passed_checks = sum([
                verification_results['solo_button_active'],
                verification_results['track_element_found'],
                verification_results['other_solos_inactive'],
                verification_results['track_name_match']
            ])
            
            total_checks = len(verification_results)
            verification_score = passed_checks / total_checks
            
            logging.info(f"🔍 Track selection verification: {passed_checks}/{total_checks} checks passed ({verification_score:.1%})")
            
            # Require 100% pass rate for all verification checks
            verification_passed = verification_score >= 1.0
            
            if verification_passed:
                logging.info(f"✅ Track selection verification PASSED for {track_name}")
            else:
                logging.warning(f"⚠️ Track selection verification FAILED for {track_name}")
                logging.warning(f"   Failed checks: {[k for k, v in verification_results.items() if not v]}")
            
            return verification_passed
            
        except Exception as e:
            logging.error(f"❌ Error during track selection verification: {e}")
            return False  # Fail safely
