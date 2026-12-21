#!/usr/bin/env python3
"""
Modular Karaoke-Version.com Automation Library
Centralizes all automation logic into reusable components
"""

import logging
import signal
import sys
import time
from pathlib import Path

from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException

from packages.authentication import LoginManager
from packages.browser import ChromeManager
from packages.configuration import ConfigurationManager
from packages.configuration.config import BETWEEN_TRACKS_PAUSE, BROWSER_CASCADE_ABORT_AFTER
from packages.download_management import DownloadManager
from packages.file_operations import FileManager
from packages.progress import ProgressTracker, StatsReporter
from packages.track_management import TrackManager
from packages.utils import setup_logging
from packages.utils.bot_challenge import (
    CHALLENGE_SOLVE_TIMEOUT_S,
    BotChallengeError,
    notify_user,
    wait_for_clearance,
)
from packages.utils.track_files import find_leftovers, is_usable_track, set_aside

# Chrome died: nothing else in the run can work. Re-raised past the
# per-track `except Exception` handlers so the run stops.
CHROME_GONE = (InvalidSessionIdException, NoSuchWindowException)
# Errors that end the batch instead of just the current song.
RUN_STOPPERS = (*CHROME_GONE, BotChallengeError)
# Why a browser download was not attempted: the page's key or intro count
# was wrong and setting them again didn't take (finding F9).
MIXER_STATE_REASON = "key or intro count not set on the page"


def _interrupt_handler(signum, frame):
    """SIGINT/SIGTERM: unwind like Ctrl-C, so the run prints its summary and
    the __main__ cleanup quits Chrome."""
    raise KeyboardInterrupt


def _ignore_signals():
    """Set while cleaning up, so a second Ctrl-C can't abandon Chrome's quit."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


def exit_code_for(ok, interrupted):
    """0 clean run, 1 anything missing or failed (or an exception, ok=None),
    130 interrupted."""
    if interrupted:
        return 130
    return 0 if ok is True else 1

# Setup logging (will be reconfigured based on debug mode)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)



class KaraokeVersionAutomator:
    """Main automation class that coordinates all functionality"""
    
    def __init__(self, headless=False, show_progress=True, config_file="songs.yaml", max_tracks_per_song=None, direct_api=True,
                 keep_leftovers=False):
        """
        Initialize automator

        Args:
            headless (bool): Run browser in headless mode (True) or visible mode (False)
            show_progress (bool): Show progress bar during downloads (True) or use simple logging (False)
            config_file (str): Path to songs configuration file
            max_tracks_per_song (int): Maximum tracks to process per song (None = all tracks)
            direct_api (bool): Use direct-API HTTP path (default). Set False to fall back
                to the legacy Selenium per-track download flow.
            keep_leftovers (bool): Keep `.leftover` files even in a complete
                song folder (the end of the run deletes them otherwise).
        """
        self.headless = headless
        self.show_progress = show_progress
        self.max_tracks_per_song = max_tracks_per_song
        self.direct_api = direct_api
        self.keep_leftovers = keep_leftovers
        self.config_manager = ConfigurationManager(config_file)
        self.progress = ProgressTracker(show_display=show_progress) if show_progress else None
        self.stats = StatsReporter()  # Always track stats
        self.failed_downloads = []  # Track failures for retry
        self._song_tracks = []  # (song, tracks) checked again at end of run
        self._downloaded = set()  # (song url, track index) counted as downloaded
        # End-of-run reporting: the summary's truth is the song folder.
        self._track_reasons = {}  # (song url, track index) -> last failure reason
        self._final_missing = []  # (song, track, reason) without .mp3 at end of run
        self._song_failures = []  # (song, reason) for songs not (fully) processed
        self._flag_error = None  # the end-of-run check itself failed
        self._abort_reason = None  # the run ended early (exception, interrupt)
        self._run_stopped = False  # Chrome gone or CAPTCHA unsolved: no more songs
        self._leftovers_deleted = []  # .leftover paths deleted at end of run
        self._leftovers_kept = []  # (path, reason) for .leftover files kept

        # Initialize browser manager
        self.chrome_manager = ChromeManager(headless=headless)
        # Folders first: a missing download drive must fail before Chrome
        # starts, or the Chrome process is left running (F32).
        self.chrome_manager.setup_folders()
        self.chrome_manager.setup_driver()
        
        # Get driver and wait from chrome manager
        self.driver = self.chrome_manager.driver
        self.wait = self.chrome_manager.wait
        
        # Initialize managers
        self.login_handler = LoginManager(self.driver, self.wait)
        self.file_manager = FileManager()
        self.track_manager = TrackManager(
            self.driver, self.wait, challenge_solver=self._solve_bot_challenge
        )
        
        self.download_manager = DownloadManager(
            self.driver,
            self.wait,
            progress_tracker=self.progress,
            file_manager=self.file_manager,
            chrome_manager=self.chrome_manager,
            stats_reporter=self.stats,
        )
        
        # Connect track manager with progress tracker (still using setter for now)
        if self.progress:
            self.track_manager.set_progress_tracker(self.progress)
    
    
    def login(self, force_relogin=False):
        """Login using centralized login handler with session persistence"""
        return self.login_handler.login_with_session_persistence(force_relogin=force_relogin)
    
    def _solve_bot_challenge(self):
        """Get a Fastly CAPTCHA solved by the user.

        Headless runs swap in a visible browser on the same profile at the
        challenged page, then swap back to headless: the clearance cookie
        persists in chrome_profile/ (verified 2026-10-13). --debug runs solve
        in the existing window. Raises BotChallengeError if not solved.
        """
        url = self.driver.current_url
        if self.headless:
            self._swap_browser(headless=False, url=url)
        message = (f"Solve the CAPTCHA in the Chrome window "
                   f"(waiting up to {CHALLENGE_SOLVE_TIMEOUT_S}s)")
        logging.warning(f"🛡️  Fastly bot check — {message}...")
        notify_user(message)
        cleared = wait_for_clearance(self.driver)
        if self.headless:
            self._swap_browser(headless=True, url=url)
        if not cleared:
            raise BotChallengeError(
                f"CAPTCHA not solved within {CHALLENGE_SOLVE_TIMEOUT_S}s"
            )
        logging.info("✅ Bot check cleared")

    def _swap_browser(self, *, headless, url):
        """Restart Chrome (same profile) in the given mode, open `url`, and
        hand the new driver to every component that holds one."""
        self.chrome_manager.quit()
        self.chrome_manager.headless = headless
        self.chrome_manager.setup_driver()
        self.driver = self.chrome_manager.driver
        self.wait = self.chrome_manager.wait
        for component in (self.login_handler, self.track_manager, self.download_manager):
            component.driver = self.driver
            component.wait = self.wait
        self.driver.get(url)

    def is_logged_in(self):
        """Check login status using centralized handler"""
        return self.login_handler.is_logged_in()
    
    def get_available_tracks(self, song_url):
        """Get tracks using centralized track handler"""
        return self.track_manager.discover_tracks(song_url)
    
    def solo_track(self, track_info, song_url):
        """Solo a specific track using centralized track handler"""
        return self.track_manager.solo_track(track_info, song_url)
    
    def clear_all_solos(self, song_url):
        """Clear all solo buttons using centralized track handler"""
        return self.track_manager.clear_all_solos(song_url)
    
    def ensure_only_track_active(self, target_index, song_url):
        """Smart solo management - only deactivate conflicting tracks"""
        return self.track_manager.ensure_only_track_active(target_index, song_url)
    
    def load_songs_config(self):
        """Load songs from configuration"""
        return self.config_manager.load_songs_config()

    def sanitize_filename(self, filename):
        """Clean filename for saving"""
        return self.download_manager.sanitize_filesystem_name(filename)
    
    def run_automation(self):
        """Run the whole batch. Returns True only when the end-of-run summary
        is clean: every expected track on disk and no song failed.

        One song's unexpected error is recorded and the run moves on; only
        the run-stoppers (Chrome gone, an unsolved CAPTCHA) end the batch.
        """
        try:
            if not self._setup_automation_session():
                return False

            songs = self.load_songs_config()
            if not songs:
                logging.error("No songs configured")
                return False

            logging.info(f"Processing {len(songs)} songs...")
            self._process_songs(songs)
            logging.info("Automation completed")

            # Tier 2: Final retry for any remaining failures
            if self.failed_downloads and not self._run_stopped:
                self._retry_all_failures()
        except KeyboardInterrupt:
            # A second Ctrl-C must not cut the summary short; main's finally
            # restores the defaults after Chrome quits.
            _ignore_signals()
            logging.warning("🛑 Interrupted: printing what was reached, then stopping")
            if self._song_tracks or self._song_failures:
                reason = "interrupted (Ctrl-C/SIGTERM); later songs not attempted"
            else:
                reason = ("interrupted (Ctrl-C/SIGTERM) before any song's tracks "
                          "were listed; nothing downloaded")
            self._finish_run(failed=True, abort_reason=reason)
            raise
        except Exception as e:
            logging.error(f"Automation failed: {e}")
            return self._finish_run(failed=True, abort_reason=f"run failed: {e}")
        return self._finish_run(failed=False)

    def _process_songs(self, songs):
        for position, song in enumerate(songs):
            try:
                self._process_single_song(song)
            except RUN_STOPPERS as e:
                self._stop_progress_display()
                if isinstance(e, BotChallengeError):
                    cause, rest = f"bot check not solved: {e}", "not attempted (bot check)"
                else:
                    cause, rest = f"browser closed: {e}", "not attempted (browser closed)"
                logging.error(f"🛑 Stopping the run: {cause}")
                self._record_song_failure(song, cause)
                for later in songs[position + 1:]:
                    self._record_song_failure(later, rest)
                self._run_stopped = True
                return
            except Exception as e:
                self._stop_progress_display()
                logging.error(f"❌ {song['name']} failed, moving on to the next song: {e}")
                self._record_song_failure(song, f"unexpected error: {e}")

    def _stop_progress_display(self):
        """A song that raised never reaches progress.finish_song(), so its
        refresh thread would keep clearing the screen."""
        if self.progress:
            self.progress.stop_display()

    def _record_song_failure(self, song, reason):
        """A song that couldn't be (fully) processed. The summary reports it."""
        self._song_failures.append((song, reason))
        self.stats.mark_song_failed(song['name'], song['url'], reason)

    def _finish_run(self, failed, abort_reason=None):
        """End-of-run check, summary and reports, on every way out of the run.
        Returns True only when the summary is clean and the run wasn't cut
        short."""
        self._stop_progress_display()
        if abort_reason:
            self._abort_reason = abort_reason
        try:
            self._flag_missing_track_files()
        except Exception as e:
            logging.error(f"Could not check for missing track files: {e}")
            self._flag_error = str(e)
        try:
            self._clean_up_leftovers()
        except Exception as e:
            logging.error(f"Could not clean up .leftover files: {e}")
        summary_result = self._display_failure_summary()

        self._generate_final_reports(failed=failed)
        return (summary_result is True) and not failed

    def _setup_automation_session(self):
        """Setup login and verify session is ready"""
        if not self.login():
            logging.error("Login failed - cannot proceed")
            return False
        return True
    
    def _process_single_song(self, song):
        """Process a single song with all its tracks"""
        logging.info(f"Processing: {song['name']}")
        song_key = song.get('key', 0)
        
        self._log_song_configuration(song_key)
        
        if not self._verify_login_session():
            self._record_song_failure(song, "re-login failed")
            return False
        
        tracks = self.get_available_tracks(song['url'])
        if tracks:
            self._process_song_with_tracks(song, tracks, song_key)
        else:
            self._handle_no_tracks_found(song)
    
    def _log_song_configuration(self, song_key):
        """Log the current song configuration"""
        if song_key != 0:
            logging.info(f"🎵 Song configuration - Key: {song_key:+d} semitones")
        else:
            logging.info("🎵 Song configuration - Key: no adjustment")
    
    def _verify_login_session(self):
        """Verify login session is still valid"""
        if not self.is_logged_in():
            logging.error("Login session expired")
            if not self.login():
                logging.error("Re-login failed")
                return False
        return True
    
    def _process_song_with_tracks(self, song, tracks, song_key):
        """Process a song that has available tracks"""
        logging.info(f"Found {len(tracks)} tracks for {song['name']}")
        
        self._start_song_tracking(song, tracks)
        self._register_song_tracks(song, tracks)
        self._setup_mixer_controls(song, song_key)
        self._prepare_song_folder(song)
        self._download_all_tracks(song, tracks, song_key)
        self._queue_missing_track_files(song, tracks)

        # Tier 1: Retry any failures for this song
        self._retry_song_failures(song)

        self._finish_song_processing(song)
    
    def _start_song_tracking(self, song, tracks):
        """Initialize progress and statistics tracking for song"""
        if self.progress:
            self.progress.start_song(song['name'], tracks)
        self.stats.start_song(song['name'], song['url'], len(tracks))
    
    def _setup_mixer_controls(self, song, song_key):
        """Configure mixer controls for the song"""
        logging.info("🎛️ Setting up mixer controls...")
        
        intro_success = self.track_manager.ensure_intro_count_enabled(song['url'])
        if not intro_success:
            logging.warning("⚠️ Could not enable intro count - continuing anyway")
        
        # Key 0 too: the site keeps a song's key across page loads, so a page
        # can open at the key of an earlier download (smoke 2026-12-20).
        key_success = self.track_manager.adjust_key(song['url'], song_key)
        if not key_success:
            logging.warning(f"⚠️ Could not confirm key {song_key:+d} after setting it; each browser download checks it again")
    
    def _ensure_mixer_state(self, song):
        """Before a browser download: are the song's key and intro count set
        on the page? A reload (Fastly challenge, browser swap, a retry of an
        earlier song) or the site remembering an earlier key can leave them
        wrong (finding F9; docs/site-flow/2026-05-09-mixer-state-capture.md,
        "Live check, fix 4"). On a mismatch, reload the page, set them again
        (adjust_key reads the current key and clicks the difference) and
        read again. False means don't download: the render would be wrong.
        """
        key = song.get('key', 0)

        def read():
            state = self.track_manager.read_mixer_state(song['url'])
            logging.info(
                f"🎛️ mixer state for '{song['name']}': intro count={state.precount}, "
                f"key={state.pitch}, box={state.has_precount_box}"
            )
            precount_ok = state.precount == "1" or not state.has_precount_box
            if not state.has_precount_box and state.precount != "1":
                logging.warning(
                    f"⚠️ '{song['name']}': no intro-count checkbox on the page and "
                    f"intro count={state.precount}; downloading without a count-in"
                )
            # Key 0 must read as 0 too: the site remembers a song's key.
            key_ok = state.pitch == key
            return state, precount_ok and key_ok

        state, ok = read()
        if ok:
            return True
        logging.warning(
            f"🎛️ mixer state wrong (intro count={state.precount}, key={state.pitch}; "
            f"want 1, {key:+d}) — reloading and setting it again"
        )
        try:
            self.track_manager.verify_song_access(song['url'])
            self._setup_mixer_controls(song, key)
        except RUN_STOPPERS:
            raise
        except Exception as e:
            # Fail this track only; the song's other tracks still get a try.
            logging.error(f"❌ reloading '{song['name']}' to set key and intro count failed: {e}")
            return False
        _, ok = read()
        if not ok:
            logging.error(
                f"❌ key or intro count still wrong for '{song['name']}' "
                f"(page URL {self.track_manager.driver.current_url}, song URL {song['url']})"
            )
        return ok

    def _song_folder_name(self, song):
        """The song's folder: its name, plus ` (+N)` for a non-zero key, so a
        song at another key is a separate download (docs/decisions.md,
        "2026-12-20: mixer state after reload")."""
        base = song.get('name') or self.download_manager.extract_song_folder_name(song['url'])
        key = song.get('key', 0)
        return base if key == 0 else f"{base} ({key:+d})"

    def _prepare_song_folder(self, song):
        """Set aside the song folder's .crdownload files before downloading.

        Idempotent re-runs: if a track's final .mp3 already exists, the
        per-track skip in _download_single_track will skip it. A .crdownload
        here is either an interrupted download or a finished track reverted
        to its temp name, so it is renamed to `.leftover` (never deleted):
        left in place it would fool the browser path's download detection.
        """
        song_folder_name = self._song_folder_name(song)
        self.file_manager.cleanup_partial_downloads(song_folder_name)
    
    def _download_all_tracks(self, song, tracks, song_key):
        """Download all tracks for the song (or limited by max_tracks_per_song)"""
        tracks_to_process = self._limit_tracks(tracks)
        if len(tracks_to_process) < len(tracks):
            logging.info(f"📊 Limiting to {self.max_tracks_per_song} tracks (of {len(tracks)} available) per --max-tracks")

        key = song.get('key', 0)
        if self.direct_api and key == 0:
            self._download_all_tracks_direct_api(song, tracks_to_process, song_key)
            return
        if self.direct_api:
            # At a key the page's pitched-track URLs carry no source id, so
            # capture can't build trackslevels (docs/decisions.md, "keyed
            # songs stay on the browser"); the browser path checks the key on
            # the page before every download.
            logging.info(f"🎵 key {key:+d}: browser downloads (direct-API not verified at a changed key)")

        self._download_tracks_browser(song, tracks_to_process, song_key)

    def _download_tracks_browser(self, song, tracks, song_key):
        """Browser downloads for `tracks` of one song. After
        BROWSER_CASCADE_ABORT_AFTER failed tracks in a row the song is
        stopped: the rest are skipped and the song's queued failures leave
        the retry queue, so it is retried nowhere this run (docs/decisions.md,
        "2026-12-20: browser path time limits", items 3 and 5)."""
        consecutive_failures = 0
        for position, track in enumerate(tracks):
            if self._download_single_track(song, track, song_key):
                consecutive_failures = 0
            else:
                consecutive_failures += 1
            time.sleep(BETWEEN_TRACKS_PAUSE)  # Brief pause between tracks
            if consecutive_failures >= BROWSER_CASCADE_ABORT_AFTER:
                rest = tracks[position + 1:]
                logging.error(
                    f"❌ {consecutive_failures} browser downloads in a row failed for "
                    f"'{song['name']}': skipping its remaining tracks")
                reason = f"skipped after {BROWSER_CASCADE_ABORT_AFTER} browser failures in a row"
                for skipped in rest:
                    self._record_skip_due_to_cascade_abort(song, skipped, reason=reason)
                self.failed_downloads = [f for f in self.failed_downloads
                                         if f['song'] is not song]
                return

    def _download_all_tracks_direct_api(self, song, tracks_to_process, song_key):
        """Direct-API path: capture the session once, then download every
        track via HTTP (basket.php → begin_download.html → CDN MP3) without
        Selenium round-trips for solo/click/wait."""
        import requests

        from packages.download_management.direct_api.direct_downloader import (
            BasketTimeoutError,
            DirectAPIRequestError,
            DirectDownloader,
        )
        from packages.download_management.direct_api.session_capture import (
            CaptureError,
            capture_session,
        )

        try:
            ctx = capture_session(self.driver, song['url'])
        except CaptureError as e:
            logging.error(
                f"❌ direct-API capture failed: {e} — falling back to legacy "
                f"Selenium download for this song"
            )
            self._download_tracks_browser(song, tracks_to_process, song_key)
            return

        # The render follows these params, not the page: send the song's key
        # and the intro count ourselves. A reload after the intro count was set
        # (capture_session navigates when the URL string differs) leaves the
        # page default, often "0" (finding F19).
        ctx.template_params['pitch'] = str(song_key)
        if ctx.template_params.get('precount') != "1":
            logging.warning(
                f"⚠️ page intro count was {ctx.template_params.get('precount')!r}; "
                f"sending precount=1"
            )
        ctx.template_params['precount'] = "1"
        logging.info(
            f"🎯 direct-API capture: prodid={ctx.template_params['prodid']}, "
            f"s={ctx.template_params['s']}, pitch={ctx.template_params['pitch']}, "
            f"{len(ctx.cookies)} cookies"
        )

        session = requests.Session()
        for k, v in ctx.cookies.items():
            session.cookies.set(k, v)
        session.headers.update({
            "User-Agent": ctx.ua or "Mozilla/5.0",
            "Accept": "*/*",
            "Referer": song['url'],
            "X-Requested-With": "XMLHttpRequest",
        })

        downloader = DirectDownloader(session, ctx.template_params, ctx.mixer_tracks)

        song_folder_name = self._song_folder_name(song)
        song_path = self.file_manager.setup_song_folder(song_folder_name)

        # Per-track wait budget: target ~30s/track total. The polling
        # max_wait dominates failure cost; cap it tight so a single bad
        # render doesn't bleed time. Typical successful render is ~5-10s.
        DIRECT_API_MAX_WAIT_S = 25.0
        # If the server stops producing fresh renders (cart/session got
        # bad), every subsequent track will time out. Bail after 2
        # consecutive failures rather than spending N*max_wait seconds
        # on what's almost certainly a server-side issue. User can re-run.
        CASCADE_ABORT_AFTER_CONSECUTIVE_FAILURES = 2

        consecutive_failures = 0
        abort_remaining = False
        for position, track in enumerate(tracks_to_process):
            if abort_remaining:
                self._record_skip_due_to_cascade_abort(song, track)
                continue

            try:
                success = self._download_track_direct_api_clearing_challenge(
                    song, track, song_key, downloader, song_path, session,
                    max_wait=DIRECT_API_MAX_WAIT_S,
                )
            except (BasketTimeoutError, DirectAPIRequestError) as e:
                # A request that may still render late (a 503, a basket
                # request that may have reached the server, or begin_download
                # failing with a render in flight) can shift every later
                # fast-path track in this song by one (2026-10-13).
                logging.warning(
                    f"⚠️  {e} — the site may render it late and shift later "
                    f"tracks; switching the rest of '{song['name']}' to "
                    f"browser downloads"
                )
                self._download_tracks_browser(song, tracks_to_process[position:], song_key)
                break
            if not self.direct_api:
                # Run-wide switch on this track: the browser takes it and the rest.
                self._download_tracks_browser(song, tracks_to_process[position:], song_key)
                break
            if success:
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if consecutive_failures >= CASCADE_ABORT_AFTER_CONSECUTIVE_FAILURES:
                    logging.error(
                        f"❌ {consecutive_failures} consecutive direct-API "
                        f"failures for '{song['name']}' — likely a "
                        f"server-side rate-limit or session-state issue. "
                        f"Aborting remaining tracks; re-run later."
                    )
                    abort_remaining = True
            time.sleep(BETWEEN_TRACKS_PAUSE)

        # Surface identity-verification coverage where the success count is
        # reported. If the server's filename format ever drifts, every track
        # falls back to the hash-only check that allowed the 2026-07-30
        # wrong-track bug — that must not be silent.
        if downloader.label_unverified:
            logging.warning(
                f"⚠️  {downloader.label_unverified}/"
                f"{downloader.label_verified + downloader.label_unverified} "
                f"tracks could not be identity-verified against the server's "
                f"own track label (accepted on hash freshness alone). "
                f"Spot-check these files."
            )

    def _download_track_direct_api_clearing_challenge(self, song, track, song_key,
                                                      downloader, song_path, session,
                                                      *, max_wait: float):
        """Direct-API download that survives a mid-song Fastly challenge.

        Reloading the song page routes the challenge through
        verify_song_access (_solve_bot_challenge: a headless run pops up a
        visible window for the user; BotChallengeError, stopping the batch,
        only if it isn't solved in time). The fresh clearance cookies
        are copied into the HTTP session and the track is retried once.

        If HTTP is still challenged while the browser is not, the clearance
        has expired and there is no CAPTCHA to solve (seen 2026-10-13, ~1h
        after a solve). The rest of the run switches to browser downloads,
        starting with this track: this sets direct_api False and returns
        None, and the caller hands the track and the rest to the browser.
        """
        try:
            return self._download_single_track_direct_api(
                song, track, song_key, downloader, song_path, max_wait=max_wait,
            )
        except BotChallengeError as e:
            logging.warning(f"🛡️  Fastly bot check mid-song ({e}) — reloading song page")
            self.track_manager.verify_song_access(song['url'])
            for c in self.driver.get_cookies():
                session.cookies.set(c["name"], c["value"])
            try:
                return self._download_single_track_direct_api(
                    song, track, song_key, downloader, song_path, max_wait=max_wait,
                )
            except BotChallengeError:
                logging.warning(
                    "🛡️  Direct-API still challenged but the browser is not — "
                    "switching to browser downloads for the rest of this run"
                )
                self.direct_api = False
                return None

    def _record_skip_due_to_cascade_abort(self, song, track,
                                          reason="skipped after consecutive direct-API failures"):
        """Skip a track without attempting it — used after the direct-API
        or browser path has hit its consecutive-failure cap for a song. A
        track already on disk (from an earlier run) still counts as present."""
        track_name = self.sanitize_filename(track['name'])
        if self._track_file_already_exists(song, track_name):
            self._record_skip_existing(song, track, track_name)
            return
        logging.warning(f"⏭️  Skipping {track_name}: {reason}")
        if self.progress:
            self.progress.update_track_status(track['index'], 'failed')
        self._note_track_failure(song, track, reason)
        self.stats.mark_track_failed(song['name'], track_name, track['index'], reason)

    def _download_single_track_direct_api(self, song, track, song_key,
                                          downloader, song_path,
                                          *, max_wait: float = 25.0):
        """Single-track download via DirectDownloader.

        DOM `data-index` is passed straight through as `target_index`; the
        downloader builds trackslevels from `mixer.tracks` so the mapping
        is canonical (no per-song special cases — including for the click
        track, which is just mixer.tracks[0] like any other track).

        Direct-API failures are NOT auto-retried via legacy Selenium —
        legacy is also flaky after server-state issues, and per-track
        retry can balloon a single bad session into many minutes of
        wasted wait time. The user can re-run.
        """
        from packages.download_management.direct_api.direct_downloader import (
            BasketUpdateError,
            MixGenTimeout,
            MP3FetchError,
            TrackMismatchError,
        )
        from packages.download_management.direct_api.trackslevels import (
            InvalidPositionError,
        )

        track_name = self.sanitize_filename(track['name'])

        self._set_aside_unusable_track(song, track_name)
        if self._track_file_already_exists(song, track_name):
            return self._record_skip_existing(song, track, track_name)

        if self.progress:
            self.progress.update_track_status(track['index'], 'downloading')
        self.stats.record_track_start(song['name'], track_name, track['index'])

        dest = song_path / f"{track_name}.mp3"
        try:
            data_index = int(track['index'])
            result = downloader.download_track(
                target_index=data_index, dest=dest, max_wait=max_wait,
            )
            if result.verified:
                verified = f"verified '{result.server_label}'"
            elif result.server_label:
                verified = f"UNVERIFIED (hash-only; server label '{result.server_label}')"
            else:
                verified = "UNVERIFIED (no server label)"
            logging.info(
                f"✅ direct-API: {track_name} → {result.size_bytes:,} bytes "
                f"in {result.elapsed_s:.1f}s (basket {result.basket_s:.1f}s, "
                f"render {result.render_s:.1f}s, transfer {result.transfer_s:.1f}s) "
                f"[{verified}]"
            )
            if self.progress:
                self.progress.update_track_status(track['index'], 'completed', progress=100)
            self.stats.record_track_completion(
                song['name'], track_name, success=True,
                file_size=result.size_bytes,
            )
            self._mark_downloaded(song, track)
            return True
        except TrackMismatchError as e:
            # The server rendered a different track than we asked for. The
            # file is deliberately NOT saved — wrong audio under the right
            # name is worse than a missing file, because it is silent.
            logging.error(
                f"❌ direct-API wrong-track render for {track_name}: {e}"
            )
            self._note_track_failure(song, track, f"direct-API wrong-track render: {e}")
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')
            self.stats.record_track_completion(
                song['name'], track_name, success=False,
                error_message=f"wrong-track render: {e}",
            )
            return False
        except (BasketUpdateError, MixGenTimeout, MP3FetchError, InvalidPositionError) as e:
            logging.error(f"❌ direct-API failed for {track_name}: {e}")
            self._note_track_failure(song, track, f"direct-API: {e}")
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')
            self.stats.record_track_completion(
                song['name'], track_name, success=False,
                error_message=str(e),
            )
            return False
    
    def _download_single_track(self, song, track, song_key):
        """Download a single track

        Returns:
            bool: True if download succeeded, False otherwise
        """
        track_name = self.sanitize_filename(track['name'])
        success = False

        # Skip if already downloaded — makes re-runs idempotent. Only the initial
        # pass uses this fast path; the retry tier (_attempt_track_download)
        # always tries the actual download because something must have failed
        # for it to reach the retry queue.
        self._set_aside_unusable_track(song, track_name)
        if self._track_file_already_exists(song, track_name):
            return self._record_skip_existing(song, track, track_name)

        if self.progress:
            self.progress.update_track_status(track['index'], 'isolating')

        self.stats.record_track_start(song['name'], track_name, track['index'])

        if not self._ensure_mixer_state(song):
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')
            self.stats.record_track_completion(song['name'], track_name, success=False,
                                             error_message=MIXER_STATE_REASON)
            self._record_failed_download(song, track, MIXER_STATE_REASON)
            return False

        # Smart solo management - only clear conflicting tracks
        logging.debug(f"Ensuring clean solo state for {track_name} (track {track['index']})")
        self.ensure_only_track_active(track['index'], song['url'])

        if self.solo_track(track, song['url']):
            try:
                success = self.download_manager.download_current_mix(
                    song['url'],
                    track_name,
                    song_folder=self._song_folder_name(song),
                    song_name=song['name'],
                    key_adjustment=song_key,
                    track_index=track['index'],
                    song_track_names=self._song_track_names(song)
                )
            except CHROME_GONE:
                raise
            except Exception as e:
                logging.error(f"Exception during download for {track_name}: {e}")
                success = False

            if success:
                self._mark_downloaded(song, track)
            else:
                logging.error(f"Failed to download {track_name}")
                self._record_failed_download(song, track, "Download failed")
        else:
            logging.error(f"Failed to solo track {track_name}")
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')
            self.stats.record_track_completion(song['name'], track_name, success=False,
                                             error_message="Failed to solo track")
            self._record_failed_download(song, track, "Failed to solo track")

        return success

    def _track_path(self, song, track_name):
        """`<song folder>/<track_name>.mp3` in the download folder."""
        # Read fresh from the config module each call (like file_manager._download_folder)
        # so tests that monkeypatch packages.configuration.config.DOWNLOAD_FOLDER work.
        from packages.configuration import config as _config
        song_folder_name = self._song_folder_name(song)
        return Path(_config.DOWNLOAD_FOLDER) / song_folder_name / f"{track_name}.mp3"

    def _track_file_already_exists(self, song, track_name):
        """True if `<song folder>/<track_name>.mp3` is a usable MP3
        (packages/utils/track_files.py). Never moves files.

        Used to make re-runs idempotent: tracks that finished in a prior run
        get skipped instead of redownloaded. An unreadable file raises.
        """
        return is_usable_track(self._track_path(song, track_name))

    def _set_aside_unusable_track(self, song, track_name):
        """Before a download: move a junk `<track>.mp3` (read, and too small or
        not an MP3) to `.leftover`, so the new download can take its name.
        An unreadable file raises and stays where it is."""
        path = self._track_path(song, track_name)
        if path.is_file() and not is_usable_track(path):
            set_aside(path)

    def _record_skip_existing(self, song, track, track_name):
        """Mark an already-on-disk track as completed in stats/progress.

        Counts toward 'completed' (not 'failed', not a separate 'skipped' bucket
        — the user's expectation is that re-runs just look like they "worked").
        """
        # Read fresh from the config module each call (like file_manager._download_folder)
        # so tests that monkeypatch packages.configuration.config.DOWNLOAD_FOLDER work.
        from packages.configuration import config as _config
        DOWNLOAD_FOLDER = _config.DOWNLOAD_FOLDER
        song_folder_name = self._song_folder_name(song)
        existing = Path(DOWNLOAD_FOLDER) / song_folder_name / f"{track_name}.mp3"
        size = existing.stat().st_size if existing.exists() else 0
        size_mb = size / (1024 * 1024)
        logging.info(f"⏭️  Skipping {track_name} — already downloaded ({size_mb:.1f} MB)")
        self.stats.record_track_start(song['name'], track_name, track['index'])
        self.stats.record_track_completion(
            song['name'], track_name,
            success=True,
            file_size=size,
        )
        if self.progress:
            self.progress.update_track_status(track['index'], 'completed', progress=100)
        return True

    def _record_failed_download(self, song, track, reason):
        """Record a failed download for later retry

        Args:
            song (dict): Song configuration with url, name, key
            track (dict): Track info with name and index
            reason (str): Failure reason for logging
        """
        self.failed_downloads.append({
            'song': song,
            'track': track,
            'attempt': 1,
            'reason': reason
        })
        self._note_track_failure(song, track, reason)
        logging.info(f"📋 Queued for retry: {track['name']} (reason: {reason})")

    def _note_track_failure(self, song, track, reason):
        """Remember why a track failed, for the end-of-run summary. The last
        reason wins. Only a track whose .mp3 is missing at the end is listed,
        so a reason left over from a failure that a retry fixed never shows."""
        self._track_reasons[(song['url'], track['index'])] = reason

    def _register_song_tracks(self, song, tracks):
        """Expect every (limited) track of this song on disk at the end of the
        run. Registered before downloading, so a song that raises mid-way is
        still checked."""
        self._song_tracks.append((song, tracks))

    def _song_track_names(self, song):
        """The song's track names, sanitized like the track_name passed to
        download_current_mix, for its file-identity gate."""
        entry = next((t for s, t in self._song_tracks if s is song), None)
        if entry is None:
            entry = next((t for s, t in self._song_tracks if s['url'] == song['url']), [])
        return [self.sanitize_filename(t['name']) for t in entry]

    def _limit_tracks(self, tracks):
        """The tracks this run handles: all of them, or the first
        max_tracks_per_song."""
        if self.max_tracks_per_song is None:
            return tracks
        return tracks[:self.max_tracks_per_song]

    def _mark_downloaded(self, song, track):
        self._downloaded.add((song['url'], track['index']))

    def _is_downloaded(self, song, track):
        return (song['url'], track['index']) in self._downloaded

    def _missing_track_files(self, song, tracks):
        """Tracks counted as downloaded, not already queued, and without a
        usable <track>.mp3 in the song folder: the per-song check that feeds
        the Tier 1 retry. Direct-API failures and cascade-aborted tracks are
        left alone: they are deliberately not retried via the browser path
        (see _download_single_track_direct_api). The end-of-run check, over
        every expected track, is _flag_missing_track_files.
        """
        failed = {f['track']['index'] for f in self.failed_downloads
                  if f['song']['url'] == song['url']}
        return [t for t in self._limit_tracks(tracks)
                if self._is_downloaded(song, t)
                and t['index'] not in failed
                and not self._track_file_already_exists(song, self.sanitize_filename(t['name']))]

    def _queue_missing_track_files(self, song, tracks):
        """Queue tracks counted as downloaded whose final .mp3 isn't on disk.

        A finished file can be renamed back to its .part/.crdownload temp
        name after the download code has moved on (2026-12-19; see
        docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md).
        Queuing it hands it to the Tier 1 retry.
        """
        for track in self._missing_track_files(song, tracks):
            logging.warning(f"⚠️ {track['name']} has no .mp3 in the song folder after downloading")
            self._record_failed_download(song, track, "Final .mp3 missing after download")

    def _flag_missing_track_files(self):
        """End of run: every expected track of every song reached that has no
        .mp3 is listed in the summary and counted failed in the stats. This,
        not what the download code recorded, is the summary's truth."""
        self._final_missing = []
        for song, tracks in self._song_tracks:
            for track in self._limit_tracks(tracks):
                # One unreadable file must not stop the check for the rest.
                try:
                    if self._track_file_already_exists(song, self.sanitize_filename(track['name'])):
                        continue
                    reason = self._track_reasons.get(
                        (song['url'], track['index']), "no .mp3 at end of run")
                except OSError as e:
                    reason = f"existing .mp3 unreadable: {e}"
                logging.error(f"❌ {track['name']} ({song['name']}) has no .mp3 at the end of the run: {reason}")
                self._final_missing.append((song, track, reason))
                self.stats.mark_track_failed(
                    song['name'], self.sanitize_filename(track['name']), track['index'], reason)

    def _attempt_track_download(self, song, track, song_key):
        """Attempt to download a track without recording failure

        Used by retry methods to avoid double-recording failures.

        Args:
            song (dict): Song configuration
            track (dict): Track info with name and index
            song_key (int): Key adjustment

        Returns:
            bool: True if download succeeded, False otherwise
        """
        track_name = self.sanitize_filename(track['name'])
        success = False
        self._set_aside_unusable_track(song, track_name)

        if self.progress:
            self.progress.update_track_status(track['index'], 'isolating')

        if not self._ensure_mixer_state(song):
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')
            return False

        # Smart solo management
        self.ensure_only_track_active(track['index'], song['url'])

        if self.solo_track(track, song['url']):
            try:
                success = self.download_manager.download_current_mix(
                    song['url'],
                    track_name,
                    song_folder=self._song_folder_name(song),
                    song_name=song['name'],
                    key_adjustment=song_key,
                    track_index=track['index'],
                    song_track_names=self._song_track_names(song)
                )
            except CHROME_GONE:
                raise
            except Exception as e:
                logging.error(f"Exception during retry download for {track_name}: {e}")
                success = False
            if success:
                self._mark_downloaded(song, track)
        else:
            logging.error(f"Failed to solo track {track_name} during retry")
            if self.progress:
                self.progress.update_track_status(track['index'], 'failed')

        return success

    def _retry_song_failures(self, song):
        """Tier 1: Retry failed downloads for the current song

        Called after each song completes to give failed tracks a second chance
        before moving to the next song.

        Args:
            song (dict): Song configuration
        """
        # Find failures for this song with attempt=1
        song_failures = [f for f in self.failed_downloads
                        if f['song']['url'] == song['url'] and f['attempt'] == 1]

        if not song_failures:
            return

        logging.info(f"🔄 Tier 1 Retry: {len(song_failures)} failed track(s) for {song['name']}")

        for failure in song_failures:
            track = failure['track']
            track_name = self.sanitize_filename(track['name'])
            logging.info(f"🔄 Retrying: {track_name}")

            # An entry leaves the queue only when its retry succeeds; if the
            # retry raises, the song's error handler takes over and the entry
            # stays (the end-of-run check lists the track anyway).
            success = self._attempt_track_download(song, track, song.get('key', 0))

            if not success:
                # Still failed - mark as attempt 2 for Tier 2 retry
                failure['attempt'] = 2
                self._note_track_failure(song, track, "browser retry failed")
                logging.warning(f"⚠️ Retry failed for {track_name} - queued for final retry")
            else:
                self.failed_downloads.remove(failure)
                logging.info(f"✅ Retry successful for {track_name}")

    def _retry_all_failures(self):
        """Tier 2: Final retry for all remaining failed downloads

        Called after all songs complete. Gives each remaining failure
        one final attempt before marking as permanent failure.
        """
        # Find failures with attempt=2 (already failed Tier 1)
        remaining_failures = [f for f in self.failed_downloads if f['attempt'] == 2]

        if not remaining_failures:
            return

        logging.info(f"🔄 Tier 2 Final Retry: {len(remaining_failures)} track(s) remaining")
        print(f"\n{'='*60}")
        print(f"🔄 FINAL RETRY PASS: {len(remaining_failures)} failed track(s)")
        print(f"{'='*60}\n")

        for position, failure in enumerate(remaining_failures):
            song = failure['song']
            track = failure['track']
            track_name = self.sanitize_filename(track['name'])

            logging.info(f"🔄 Final retry: {track_name} from {song['name']}")

            try:
                success = self._attempt_track_download(song, track, song.get('key', 0))
            except RUN_STOPPERS as e:
                cause = "bot check" if isinstance(e, BotChallengeError) else "browser closed"
                logging.error(f"🛑 Stopping the final retry pass: {e}")
                self._note_track_failure(song, track, f"retry stopped ({cause})")
                for left in remaining_failures[position + 1:]:
                    self._note_track_failure(left['song'], left['track'],
                                             f"not retried ({cause})")
                self._run_stopped = True
                return
            except Exception as e:
                logging.error(f"❌ Final retry raised for {track_name}: {e}")
                failure['attempt'] = 3
                self._note_track_failure(song, track, f"retry error: {e}")
                continue

            if not success:
                # Permanent failure - mark as attempt 3
                failure['attempt'] = 3
                self._note_track_failure(song, track, "browser retry failed")
                logging.error(f"❌ Final retry failed for {track_name}")
            else:
                self.failed_downloads.remove(failure)
                logging.info(f"✅ Final retry successful for {track_name}")

    def _display_failure_summary(self):
        """Print the end-of-run summary. Returns True only when every expected
        track is on disk, no song failed, and the run wasn't cut short.
        Files set aside this run are listed either way; they don't make the
        run unclean."""
        clean = not (self._final_missing or self._song_failures
                     or self._flag_error or self._abort_reason)
        if clean:
            if self.show_progress:
                print("\n✅ All tracks downloaded successfully!")
            else:
                logging.info("All tracks downloaded successfully!")
            self._report_leftovers()
            return True

        lines = []
        if self._final_missing:
            lines.append(f"❌ MISSING TRACKS ({len(self._final_missing)}):")
            lines += [f"  - {track['name']} ({song['name']}): {reason}"
                      for song, track, reason in self._final_missing]
        if self._song_failures:
            lines.append(f"❌ FAILED SONGS ({len(self._song_failures)}):")
            lines += [f"  - {song['name']} ({song['url']}): {reason}"
                      for song, reason in self._song_failures]
        if self._flag_error:
            lines.append(f"❌ COULD NOT CHECK FILES: {self._flag_error}")
        if self._abort_reason:
            lines.append(f"❌ RUN STOPPED EARLY: {self._abort_reason}")

        if self.show_progress:
            print(f"\n{'='*60}")
            print("\n".join(lines))
            print(f"{'='*60}\n")
        # Printed already: log to the file only (the console handler shows
        # WARNING and up), so the summary isn't shown twice.
        log = logging.info if self.show_progress else logging.error
        for line in lines:
            log(line)
        self._report_leftovers()
        return False

    def _clean_up_leftovers(self):
        """End of run: in each song folder of the run whose every track (not
        only the --max-tracks ones) has a usable .mp3, delete the `.leftover`
        files, this run's and earlier runs'. Songs sharing a folder must all
        be complete. Elsewhere, or with --keep-leftovers, keep and list them:
        a leftover can be the only copy of a track (docs/decisions.md,
        "2026-12-21: delete leftovers once the song is complete")."""
        from packages.configuration import config as _config
        self._leftovers_deleted, self._leftovers_kept = [], []
        by_folder = {}
        for song, tracks in self._song_tracks:
            folder = Path(_config.DOWNLOAD_FOLDER) / self._song_folder_name(song)
            by_folder.setdefault(folder, []).append((song, tracks))
        for folder, entries in by_folder.items():
            # One folder's error must not hide the rest from the summary.
            try:
                self._clean_up_folder_leftovers(entries, find_leftovers(folder))
            except OSError as e:
                self._leftovers_kept.append((folder, f"could not check: {e}"))

    def _clean_up_folder_leftovers(self, entries, leftovers):
        """Delete one song folder's leftovers if every song in `entries`
        is complete on disk; otherwise keep them with the reason."""
        if not leftovers:
            return
        if self.keep_leftovers:
            reason = "--keep-leftovers"
        elif all(self._song_complete_on_disk(song, tracks) for song, tracks in entries):
            reason = None
        else:
            reason = "not every track of the song has a usable .mp3"
        for path in leftovers:
            if reason:
                self._leftovers_kept.append((path, reason))
                continue
            try:
                path.unlink()
            except OSError as e:
                self._leftovers_kept.append((path, f"delete failed: {e}"))
                continue
            logging.info(f"🗑️ Deleted {path}")
            self._leftovers_deleted.append(path)

    def _song_complete_on_disk(self, song, tracks):
        """True when every track has a usable .mp3; an unreadable one counts
        as missing."""
        try:
            return all(self._track_file_already_exists(song, self.sanitize_filename(t['name']))
                       for t in tracks)
        except OSError:
            return False

    def _report_leftovers(self):
        """List the `.leftover` files deleted and kept at the end of the run.
        Printed with the progress display, then logged to the file only;
        without it the kept list is a WARNING, so the console shows it."""
        deleted, kept = [], []
        if self._leftovers_deleted:
            deleted.append(f"🗑️ DELETED {len(self._leftovers_deleted)} LEFTOVER(S), song complete:")
            deleted += [f"  - {path}" for path in self._leftovers_deleted]
        if self._leftovers_kept:
            kept.append(f"📦 LEFTOVERS KEPT ({len(self._leftovers_kept)}), check and delete by hand:")
            kept += [f"  - {path}: {reason}" for path, reason in self._leftovers_kept]
        if self.show_progress and (deleted or kept):
            print("\n".join(deleted + kept))
        for line in deleted:
            logging.info(line)
        for line in kept:
            (logging.info if self.show_progress else logging.warning)(line)

    def _finish_song_processing(self, song):
        """Complete song processing and cleanup"""
        self.clear_all_solos(song['url'])
        
        if self.progress:
            self.progress.finish_song()
        
        self.stats.finish_song(song['name'])
    
    def _handle_no_tracks_found(self, song):
        """Handle case where no tracks are found for a song"""
        logging.error(f"No tracks found for {song['name']}")
        self.stats.start_song(song['name'], song['url'], 0)
        self.stats.finish_song(song['name'])
        self._record_song_failure(song, "no tracks found")
    
    def _generate_final_reports(self, failed=False):
        """Generate and display final statistics reports"""
        try:
            if self.show_progress:
                print("\n" + "="*80)
                if failed:
                    print("📊 GENERATING FINAL STATISTICS REPORT (AUTOMATION FAILED)")
                else:
                    print("📊 GENERATING FINAL STATISTICS REPORT...")
                print("="*80)
                
                final_report = self.stats.generate_final_report()
                print(final_report)

            else:
                # Use logging for non-display mode
                if failed:
                    logging.info("Generating final statistics report (automation failed)")
                else:
                    logging.info("Generating final statistics report")
                
                final_report = self.stats.generate_final_report()
                logging.info(f"Final report:\n{final_report}")

            filename = "logs/automation_stats_failed.json" if failed else "logs/automation_stats.json"
            stats_saved = self.stats.save_detailed_report(filename)
            
            if stats_saved and not failed:
                if self.show_progress:
                    print(f"\n📁 Detailed statistics saved to: {filename}")
                else:
                    logging.info(f"Detailed statistics saved to: {filename}")

        except Exception as e:
            logging.error(f"Error generating final statistics report: {e}")


if __name__ == "__main__":
    import argparse
    
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Karaoke-Version.com Track Automation')
    parser.add_argument('--debug', action='store_true', 
                       help='Run in debug mode with visible browser and detailed file logging')
    parser.add_argument('--force-login', action='store_true',
                       help='Force fresh login instead of using saved session')
    parser.add_argument('--max-tracks', type=int, default=None,
                       help='Maximum tracks per song to process (default: all tracks)')
    parser.add_argument('--keep-leftovers', action='store_true',
                       help='Keep .leftover files even in a complete song folder '
                            '(the end of the run deletes them otherwise).')
    parser.add_argument('--legacy-selenium-download', action='store_true',
                       help='Opt out of the direct-HTTP download path and use the legacy Selenium '
                            'click-driven flow instead. ~2x slower per track but useful for '
                            'A/B comparison or if the site changes the inline mixer init script.')
    args = parser.parse_args()

    # Setup logging based on debug mode
    setup_logging(args.debug)
    
    # Set browser mode
    headless_mode = not args.debug
    
    # Initialize automator with appropriate mode
    automator = None
    
    # Ctrl-C / SIGTERM unwind as KeyboardInterrupt: run_automation prints the
    # summary, and the finally block below quits Chrome.
    signal.signal(signal.SIGINT, _interrupt_handler)
    signal.signal(signal.SIGTERM, _interrupt_handler)
    ok = None
    interrupted = False

    try:
        automator = KaraokeVersionAutomator(
            headless=headless_mode,
            show_progress=True,
            max_tracks_per_song=args.max_tracks,
            direct_api=not args.legacy_selenium_download,
            keep_leftovers=args.keep_leftovers,
        )
        
        # Override login method if force login requested
        if args.force_login:
            logging.info("🔄 Force login requested via command line")
            original_run = automator.run_automation
            def run_with_force_login():
                # Step 1: Login (force relogin)
                if not automator.login(force_relogin=True):
                    logging.error("Login failed")
                    return False
                return original_run()
            automator.run_automation = run_with_force_login
        
        # Run the automation
        ok = automator.run_automation()

    except KeyboardInterrupt:
        interrupted = True
        logging.info("🛑 Automation interrupted by user")
    except Exception as e:
        logging.error(f"💥 Fatal error during automation: {e}")
        sys.exit(1)
    finally:
        # A second Ctrl-C must not abandon Chrome's quit (it can wait up to
        # 60 s for downloads); defaults come back once cleanup is done.
        _ignore_signals()
        # Comprehensive cleanup - ensure browser resources are properly closed
        if automator:
            try:
                # Only use chrome_manager.quit() to avoid duplicate cleanup
                if hasattr(automator, 'chrome_manager') and automator.chrome_manager:
                    logging.info("🧹 Cleaning up Chrome manager...")
                    automator.chrome_manager.quit()
                elif hasattr(automator, 'driver') and automator.driver:
                    # Fallback if chrome_manager is not available
                    logging.info("🧹 Cleaning up browser driver...")
                    try:
                        automator.driver.quit()
                    except Exception as e:
                        if "connection refused" not in str(e).lower():
                            logging.debug(f"Driver cleanup error: {e}")

                logging.info("✅ Resource cleanup completed successfully")
                
            except Exception as cleanup_error:
                logging.error(f"⚠️ Error during resource cleanup: {cleanup_error}")
                # Don't raise - we don't want cleanup errors to mask the original error
        # A hung exit (a non-daemon download monitor can run up to 90 s) can
        # still be interrupted.
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)

    sys.exit(exit_code_for(ok, interrupted))
