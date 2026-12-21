"""Is a track file a usable MP3, and how to move a bad one out of the way.

A track counts as present only when it passes `is_usable_track`: re-runs
skip present tracks, so a junk or truncated `<track>.mp3` would otherwise
never be downloaded again. Files are set aside, never overwritten; the
end of the run deletes them only from a song folder whose every track is
present (`KaraokeVersionAutomator._clean_up_leftovers`). Why and the
measurement behind the floor: `docs/decisions.md`, "2026-12-20: direct-API
safety" and "2026-12-21: delete leftovers once the song is complete".
"""

import logging
import os
import re
import stat
from pathlib import Path

logger = logging.getLogger(__name__)

# Every library track measured on 2026-12-20 is at least 5.6 MB.
MIN_TRACK_BYTES = 256 * 1024

LEFTOVER_SUFFIX = ".leftover"

# A name set_aside gives: `<name>.leftover` or `<name>.leftover.<N>`.
_LEFTOVER_NAME = re.compile(r".+\.leftover(\.\d+)?$")


def find_leftovers(folder: Path) -> list[Path]:
    """The files in `folder` named as set_aside names them, sorted. A
    missing folder has none."""
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir()
                  if _LEFTOVER_NAME.fullmatch(p.name) and p.is_file())


def has_mp3_header(head: bytes) -> bool:
    """True for an ID3 tag or an MPEG audio frame sync."""
    if head.startswith(b"ID3"):
        return True
    return len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0


def is_usable_track(path: Path) -> bool:
    """True when `path` is a regular file of at least MIN_TRACK_BYTES that
    starts with an MP3 header. A missing path is False; any other OSError
    propagates, so an unreadable file is never mistaken for junk."""
    # path.stat(), not is_file(): is_file() turns every OSError into False.
    try:
        st = path.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_size < MIN_TRACK_BYTES:
            return False
        with path.open("rb") as f:
            return has_mp3_header(f.read(3))
    except FileNotFoundError:
        return False


def set_aside(path: Path) -> Path:
    """Rename `path` to the first free `<name>.leftover[.N]` beside it and
    return the new path. Never overwrites; OSError propagates."""
    size = path.stat().st_size
    candidate = path.with_name(path.name + LEFTOVER_SUFFIX)
    n = 0
    while candidate.exists():
        n += 1
        candidate = path.with_name(f"{path.name}{LEFTOVER_SUFFIX}.{n}")
    os.rename(path, candidate)
    logger.warning(f"set aside {path.name} ({size} bytes) as {candidate.name}")
    return candidate
