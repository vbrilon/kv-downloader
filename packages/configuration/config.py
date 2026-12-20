"""
Application Configuration
Contains only configuration values and constants
Logic moved to config_manager.py for clean separation
"""

import os

from dotenv import load_dotenv

load_dotenv()

# Karaoke-Version.com credentials
USERNAME = os.getenv("KV_USERNAME")
PASSWORD = os.getenv("KV_PASSWORD")

# Download settings
DOWNLOAD_FOLDER = os.getenv("DOWNLOAD_FOLDER", "./downloads")
DELAY_BETWEEN_DOWNLOADS = 5  # seconds - increased for processing time
MAX_RETRIES = 3
DOWNLOAD_TIMEOUT = 30  # seconds to wait for download to complete

# Track isolation timing settings
SOLO_ACTIVATION_DELAY = 5.0   # seconds to wait after solo button activation for audio sync (restored from pre-optimization)
SOLO_ACTIVATION_DELAY_SIMPLE = 7.0   # seconds for simple arrangements (8 tracks or fewer) - optimized from 15.0s
SOLO_ACTIVATION_DELAY_COMPLEX = 10.0  # seconds for complex arrangements (9+ tracks) - optimized from 21.0s

# Bass/drums need a slightly longer ceiling than the simple/complex defaults.
# Click tracks used to have a separate 12s timeout; that masked a silent
# native-click failure (see solo_track), not real server-side delay. Once the
# click was switched to js_click_with_scroll, click tracks land within the
# standard adaptive timeout like every other track, so the constant is gone.
SOLO_ACTIVATION_DELAY_SPECIAL = 10.0

# WebDriver Timeouts
WEBDRIVER_DEFAULT_TIMEOUT = 10
WEBDRIVER_SHORT_TIMEOUT = 3
WEBDRIVER_BRIEF_TIMEOUT = 2
WEBDRIVER_MICRO_TIMEOUT = 0.5

# Sleep/Delay Constants
PROGRESS_UPDATE_INTERVAL = 0.5
CLICK_HANDLER_DELAY = 0.5
TRACK_INTERACTION_DELAY = 0.5
# Tier 1 perf tweak (2026-05-08): tightened from 0.5s. Kept >0 so post-download
# UI events (modal close, button-state update) finish settling before we solo
# the next track. 0.2s is well above the observed settle time and a 5x
# improvement in cumulative pause time over a 15-track song.
BETWEEN_TRACKS_PAUSE = 0.2
RETRY_VERIFICATION_DELAY = 2

# Retry and Loop Constants
TRACK_SELECTION_MAX_RETRIES = 3
SOLO_BUTTON_MAX_RETRIES = 3
SOLO_ACTIVATION_MAX_WAIT = 10
FILE_OPERATION_MAX_WAIT = 30
DOWNLOAD_MAX_WAIT = 90
DOWNLOAD_COMPLETION_TIMEOUT = 60

# Polling Intervals
# Tier 1 perf tweak (2026-05-08): tightened from 3s. The actual download
# completion fires at server-determined times (after ~14s of mix generation);
# the polling interval bounds how late we DETECT completion. 1s polling means
# at most ~1s of detection lag per track. Each poll is one cached directory
# scan (2s TTL) so the cost is negligible.
DOWNLOAD_CHECK_INTERVAL = 1
FILE_CHECK_INTERVAL = 1
SOLO_CHECK_INTERVAL = 0.5
DOWNLOAD_MONITORING_INITIAL_WAIT = 10  # Performance optimization: reduced from 15s - test server generation reliability

# Session Constants
SESSION_MAX_AGE_SECONDS = 24 * 60 * 60  # 24 hours

# UI Constants
PROGRESS_BAR_WIDTH = 20
LOG_INTERVAL_SECONDS = 10
PROGRESS_UPDATE_LOG_INTERVAL = 20

# File Matching Constants
FILE_MATCH_MIN_RATIO = 0.3
FILE_MATCH_HIGH_RATIO = 0.7
TRACK_MATCH_MIN_RATIO = 0.6

# URLs
LOGIN_URL = os.getenv("KV_LOGIN_URL", "https://www.karaoke-version.com/login")

# Configuration files
SONGS_CONFIG_FILE = "songs.yaml"

