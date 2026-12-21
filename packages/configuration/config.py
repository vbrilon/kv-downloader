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

# Track isolation timing settings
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
# Tier 1 perf tweak (2026-05-08): tightened from 0.5s. Kept >0 so post-download
# UI events (modal close, button-state update) finish settling before we solo
# the next track. 0.2s is well above the observed settle time and a 5x
# improvement in cumulative pause time over a 15-track song.
BETWEEN_TRACKS_PAUSE = 0.2
RETRY_VERIFICATION_DELAY = 2

# Retry and Loop Constants
SOLO_BUTTON_MAX_RETRIES = 3
FILE_OPERATION_MAX_WAIT = 30
DOWNLOAD_MAX_WAIT = 90
# Browser download tries (docs/decisions.md, "2026-12-20: browser path time
# limits (Phase 4 step 2)"); seconds, counted from the download click.
BROWSER_FILE_START_LIMIT = 60   # a file must appear by then
BROWSER_LATE_FILE_WAIT = 30     # then wait this long for a late file
BROWSER_STALL_LIMIT = 30        # a growing partial may pause this long
BROWSER_TRANSFER_LIMIT = 300    # cap while a partial keeps growing
BROWSER_CASCADE_ABORT_AFTER = 3  # failed browser tracks in a row stop a song
DOWNLOAD_COMPLETION_TIMEOUT = 60

# Polling Intervals
# Tier 1 perf tweak (2026-05-08): tightened from 3s. The actual download
# completion fires at server-determined times (after ~14s of mix generation);
# the polling interval bounds how late we DETECT completion. 1s polling means
# at most ~1s of detection lag per track. Each poll is one cached directory
# scan (2s TTL) so the cost is negligible.
DOWNLOAD_CHECK_INTERVAL = 1
# quit() waits only on a .crdownload modified within this many seconds: a
# live Chrome download keeps writing, while a finished track reverted to its
# temp name (a rename) keeps its old mtime (Phase 3 fix 3, F17).
DOWNLOAD_ACTIVE_WINDOW_S = 30

# UI Constants
PROGRESS_BAR_WIDTH = 20
LOG_INTERVAL_SECONDS = 10
PROGRESS_UPDATE_LOG_INTERVAL = 20

# File Matching Constants
FILE_MATCH_MIN_RATIO = 0.3
FILE_MATCH_HIGH_RATIO = 0.7
TRACK_MATCH_MIN_RATIO = 0.6

