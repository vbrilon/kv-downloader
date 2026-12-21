"""DirectDownloader — replaces the per-track Selenium download flow with
three HTTP calls (basket.php → begin_download.html polling → MP3 fetch).

Lifecycle:
    dl = DirectDownloader(session, template_params, mixer_tracks)
    for K in range(len(mixer_tracks)):
        result = dl.download_track(target_index=K, dest=Path(...), max_wait=25)

The instance maintains `_last_hash` across calls so repeat downloads only
need to wait for the CDN URL hash to flip — no extra round-trips.

A render is accepted only when it is BOTH fresh (hash differs from the last
download) AND identified as the requested track by the server's own filename
label. Hash-freshness alone is not sufficient: under server congestion the
site can return a NEW hash carrying the PREVIOUS track's audio, which used to
be saved silently under the requested track's name (2026-07-30; see
docs/investigations/2026-07-30-wrong-track-audio.md). When the label cannot be
resolved the downloader falls back to hash-only and counts the track in
`label_unverified` rather than failing.

`target_index` is the DOM data-index (== position in mixer.tracks); the
trackslevels position used internally is target_index + 1 (the Mixer JS
class uses N positions for N tracks, with a leading bare flag at pos 0).
This off-by-one mapping was verified empirically — see
docs/site-flow/trackslevels-format.md.
"""

import logging
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import unquote, urlencode

import requests
import urllib3

from ...utils.bot_challenge import BotChallengeError, is_challenge_html
from ...utils.track_files import MIN_TRACK_BYTES, has_mp3_header, set_aside
from .trackslevels import MixerTrack, build_trackslevels

logger = logging.getLogger(__name__)

# Total time one MP3 fetch try may take. The request's `timeout=180` is per
# read, so a slow trickle never trips it (2026-10-13: three tracks took
# 317-481 s). Past this the try fails and `_fetch_mp3_with_retry` reconnects.
# Normal transfers take 2-12 s (docs/decisions.md, "MP3 transfer deadline").
MP3_TRANSFER_DEADLINE_S = 90.0


# ----------------------------------------------------------------------
# Errors
# ----------------------------------------------------------------------


class BasketUpdateError(RuntimeError):
    """basket.php failed in a way that leaves no render behind: the request
    never reached the server (connect timeout, refused, DNS), or a non-200
    other than 503. Includes a body excerpt when there is one."""


class BasketTimeoutError(RuntimeError):
    """basket.php returned 503 (Fastly "first byte timeout"), or a request
    error after which the server may have the request (read timeout, reset
    after send).

    The origin may still process the request and render it late. On
    2026-10-13 every direct-API track downloaded after such a 503 in the
    same song held the PREVIOUS track's audio, even though the server's
    filename label named the requested track. Deliberately not a
    BasketUpdateError, so it escapes the per-track handler and the
    orchestrator can move the rest of the song to browser downloads.
    """


class DirectAPIRequestError(RuntimeError):
    """begin_download.html was unreachable or answered non-200: on the
    baseline snapshot, or on any poll when no render was accepted by the
    deadline (a failed poll may have hidden the render). A render
    may be in flight, so the orchestrator moves the rest of the song to the
    browser, as for BasketTimeoutError."""


class MixGenTimeout(TimeoutError):
    """begin_download.html never reported a fresh CDN URL hash within the
    allotted time. Means server-side mix-gen is stalled or never fired."""


class MP3FetchError(RuntimeError):
    """The CDN MP3 GET failed: network error, non-200, or a body that isn't
    a whole MP3 (empty, HTML, short of Content-Length, under the track
    floor, or no MP3 header)."""


class InvalidMP3UrlError(ValueError):
    """A CDN URL was missing the expected /sl/<key>/<hash>/ shape — fail
    fast rather than silently hang the polling loop."""


class TrackMismatchError(RuntimeError):
    """The server rendered a track other than the one requested, and kept
    doing so until the deadline. Distinct from MixGenTimeout (server
    stalled) so logs and stats can tell the two apart."""


# ----------------------------------------------------------------------
# Pure helpers (also used by callers/tests)
# ----------------------------------------------------------------------


_MP3_URL_RE = re.compile(
    r'https?://c\d+\.recis\.io/sl/[^"\'<>\s]+\.mp3[^"\'<>\s]*',
    re.IGNORECASE,
)

_HASH_RE = re.compile(r"/sl/[^/]+/([a-f0-9]+)/", re.IGNORECASE)


def extract_mp3_url(html: Optional[str]) -> Optional[str]:
    """Pull the first c*.recis.io MP3 URL out of begin_download.html
    response. Returns None if the response doesn't contain one."""
    if not html:
        return None
    m = _MP3_URL_RE.search(html)
    return m.group(0) if m else None


# The server names each rendered MP3 after the track it soloed:
#   Toto_Hold_the_Line(Lead_Electric_Guitar_Custom_Backing_Track).mp3
# This is the server's authoritative statement of what it rendered — see
# docs/investigations/2026-05-09-direct-api-mapping-precount-cascade.md §1.
# The site names a download `<Artist>_<Title>(<Track_Label>_Custom_Backing_Track<key>).mp3`,
# <key> being empty at key 0 or e.g. `+2`; Chrome adds ` (N)` before `.mp3`
# when the name is taken. Format and evidence:
# docs/site-flow/download-filename-format.md.
_LABEL_TAIL_RE = re.compile(r"_custom_backing_track([+-]\d+)?\)$", re.IGNORECASE)
_CHROME_DUPLICATE_RE = re.compile(r" \(\d+\)$")


def extract_filename(url: Optional[str]) -> Optional[str]:
    """Return the URL-decoded filename component of a CDN URL."""
    if not url:
        return None
    return unquote(url.split("?")[0].rsplit("/", 1)[-1])


def parse_download_filename(fname: Optional[str]) -> Optional[tuple]:
    """Return `(label, key)` from a site download filename, or None when the
    name carries no site track label.

    `label` has `_` turned into spaces (case kept); `key` is the `+N`/`-N`
    suffix as an int, 0 when absent. One trailing Chrome duplicate suffix
    ` (N)` is ignored.

    Walks BACKWARD from the label's closing paren with a depth counter to
    find its balancing '(' — a regex anchored on the leftmost '(' would
    capture garbage for songs whose *title* contains parentheses, e.g.
    `Ricky_Livin_la_Vida_Loca_(Radio_Edit)(Bass_Custom_Backing_Track).mp3`.
    """
    if not fname or not fname.lower().endswith(".mp3"):
        return None

    stem = _CHROME_DUPLICATE_RE.sub("", fname[:-4])
    tail = _LABEL_TAIL_RE.search(stem)
    if not tail:
        return None
    key = int(tail.group(1)) if tail.group(1) else 0

    end = tail.start()
    depth = 0
    for i in range(end - 1, -1, -1):
        char = stem[i]
        if char == ")":
            depth += 1
        elif char == "(":
            if depth == 0:
                label = stem[i + 1:end].replace("_", " ").strip()
                return (label, key) if label else None
            depth -= 1
    return None


def extract_track_label(url: Optional[str]) -> Optional[str]:
    """Pull the server's track label out of a CDN URL filename.

    Returns None when the filename carries no label, or carries a key
    suffix (the direct path only renders key 0; fix 4) — callers must treat
    that as "unknown", never as a mismatch.
    """
    parsed = parse_download_filename(extract_filename(url))
    if parsed is None or parsed[1] != 0:
        return None
    return parsed[0]


def normalize_label(text: Optional[str]) -> str:
    """Fold a track name to a comparable form: accents stripped to ASCII,
    lowercased, non-alphanumerics removed. Makes '_' vs ' ' vs '()' and
    server-side transliteration irrelevant."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return "".join(c for c in stripped.lower() if c.isalnum())


def identify_track_name(label: Optional[str], names) -> Optional[int]:
    """Resolve a track label to a position in `names`, or None if it cannot
    be resolved *unambiguously*.

    Exact match first, then containment — each accepted only when exactly
    one name matches. Both steps are needed:

    - Exact-only fails the click track: the server says "Click" while the
      page calls it "Intro count Click".
    - Containment-only picks the wrong track when one name contains
      another ("Lead Vocal" vs "Lead Vocal (ad lib)"); the exact pass
      claims those first.

    None means "don't know".
    """
    needle = normalize_label(label)
    if not needle:
        return None

    folded = [normalize_label(n) for n in names]
    exact = [i for i, f in enumerate(folded) if f == needle]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None  # duplicate names — ambiguous

    partial = [i for i, f in enumerate(folded) if needle in f]
    return partial[0] if len(partial) == 1 else None


def identify_track(
    label: Optional[str], mixer_tracks: List[MixerTrack]
) -> Optional[int]:
    """Resolve a server track label to a DOM index (see
    `identify_track_name`); None means "don't know" — the caller falls back
    rather than rejecting."""
    pos = identify_track_name(label, [t.description for t in mixer_tracks])
    return None if pos is None else mixer_tracks[pos].index


def url_hash(url: Optional[str]) -> str:
    """Extract the per-mix hash from a CDN URL.

    Real shape: https://c1.recis.io/sl/k/aca6624e80abc111/file.mp3 → 'aca6624e80abc111'

    Raises InvalidMP3UrlError on missing/malformed URL — see plan-review
    concern #4 (silent None would cause infinite-poll hangs).
    """
    if not url:
        raise InvalidMP3UrlError(f"empty/None URL: {url!r}")
    m = _HASH_RE.search(url)
    if not m:
        raise InvalidMP3UrlError(
            f"URL does not match expected /sl/<key>/<hash>/ shape: {url!r}"
        )
    return m.group(1)


# ----------------------------------------------------------------------
# DirectDownloader
# ----------------------------------------------------------------------


@dataclass
class DownloadResult:
    path: Path
    url: str
    size_bytes: int
    elapsed_s: float
    # The server's own label for what it rendered, or None when the
    # filename carried no resolvable label (hash-only fallback).
    server_label: Optional[str] = None
    # True only when the server's label named the requested track; False on
    # the hash-only fallback, even if a (non-matching) label was present.
    verified: bool = False
    # Per-step wall time, so a slow track shows where the time went.
    # basket_s includes the first call's baseline begin_download snapshot.
    basket_s: float = 0.0
    render_s: float = 0.0
    transfer_s: float = 0.0


class DirectDownloader:
    BASKET_URL = "https://www.karaoke-version.com/basket.php"
    BEGIN_URL = "https://www.karaoke-version.com/my/begin_download.html"

    def __init__(
        self,
        session,
        template_params: Dict[str, str],
        mixer_tracks: List[MixerTrack],
    ):
        self.session = session
        self.template_params = dict(template_params)
        self.mixer_tracks = mixer_tracks
        self._last_hash: Optional[str] = None
        self._last_filename: Optional[str] = None
        self._last_begin_body = ""
        # Per-session tallies so a run can report how many tracks were
        # actually identity-verified vs accepted on the hash-only fallback.
        self.label_verified = 0
        self.label_unverified = 0

    # -- public --------------------------------------------------------

    def download_track(
        self,
        target_index: int,
        dest: Path,
        *,
        max_wait: float = 60.0,
        poll_interval: float = 2.0,
        level: int = 100,
        fetch_max_attempts: int = 3,
        fetch_retry_backoff: float = 1.0,
    ) -> DownloadResult:
        """Solo `mixer_tracks[target_index]` on the server, wait for the
        mix to render, fetch the MP3 to `dest`. Transient CDN failures
        are retried up to `fetch_max_attempts` times with exponential
        backoff (`fetch_retry_backoff` * 2**attempt)."""
        t0 = time.monotonic()

        # 1. Snapshot baseline hash on first call.
        if self._last_hash is None:
            snap_url = self._begin_download_url()
            self._last_hash = url_hash(snap_url) if snap_url else None

        # 2. Overwrite the server-side basket with our trackslevels.
        new_levels = build_trackslevels(
            self.mixer_tracks, target_index=target_index, level=level
        )
        self._call_basket(new_levels)
        t_basket = time.monotonic()

        # 3. Poll begin_download.html until the server reports a fresh
        #    render that it identifies as the track we asked for.
        new_url, verified = self._poll_for_fresh_url(
            max_wait, poll_interval, target_index, new_levels
        )
        # Record the accepted render before the fetch: if the fetch fails,
        # the next track must not mistake this render for a fresh one.
        self._last_hash = url_hash(new_url)
        self._last_filename = extract_filename(new_url)
        t_render = time.monotonic()

        # 4. Fetch the MP3 to disk (with transient-failure retries).
        size = self._fetch_mp3_with_retry(
            new_url, dest, fetch_max_attempts, fetch_retry_backoff
        )

        t_done = time.monotonic()

        return DownloadResult(
            path=dest,
            url=new_url,
            size_bytes=size,
            elapsed_s=t_done - t0,
            server_label=extract_track_label(new_url),
            verified=verified,
            basket_s=t_basket - t0,
            render_s=t_render - t_basket,
            transfer_s=t_done - t_render,
        )

    # -- internals -----------------------------------------------------

    def _begin_download_url(self) -> Optional[str]:
        """One GET against begin_download.html; return the embedded MP3
        URL (or None if absent)."""
        url = self._build_begin_url()
        try:
            r = self.session.get(url, timeout=30)
        except requests.RequestException as e:
            raise DirectAPIRequestError(
                f"begin_download.html request failed: {e}") from e
        self._raise_if_challenged(r, "begin_download.html")
        body = r.text or ""
        if r.status_code != 200:
            raise DirectAPIRequestError(
                f"begin_download.html returned {r.status_code}; "
                f"body: {body[:200]!r}"
            )
        self._last_begin_body = body[:200]
        return extract_mp3_url(body)

    @staticmethod
    def _never_sent(e: requests.RequestException) -> bool:
        """True when the request provably never reached the server: a
        connect timeout, or a refused/DNS-failed connection (urllib3 wraps
        those as MaxRetryError(NewConnectionError); a reset after the
        request was sent arrives as ProtocolError instead)."""
        if isinstance(e, requests.ConnectTimeout):
            return True
        if isinstance(e, requests.ConnectionError) and e.args:
            inner = e.args[0]
            return (isinstance(inner, urllib3.exceptions.MaxRetryError)
                    and isinstance(inner.reason,
                                   urllib3.exceptions.NewConnectionError))
        return False

    @staticmethod
    def _raise_if_challenged(response, endpoint: str) -> None:
        """Fastly answers with an HTTP 200 challenge page, which would
        otherwise pass the status check and surface as a misleading
        MixGenTimeout."""
        if is_challenge_html(response.text):
            raise BotChallengeError(f"{endpoint} returned a Fastly bot challenge")

    def _build_begin_url(self) -> str:
        prodid = self.template_params["prodid"]
        famid = self.template_params.get("famid", "5")
        return (
            f"{self.BEGIN_URL}?id={prodid}&famid={famid}"
            f"&produced=1&method=ajax"
        )

    def _call_basket(self, trackslevels: str) -> None:
        params = dict(self.template_params)
        params["trackslevels"] = trackslevels
        url = self.BASKET_URL + "?" + urlencode(params, safe=",.-")
        t0 = time.monotonic()
        try:
            r = self.session.get(url, timeout=30)
        except requests.RequestException as e:
            if self._never_sent(e):
                raise BasketUpdateError(f"basket.php unreachable: {e}") from e
            raise BasketTimeoutError(
                f"basket.php request failed after "
                f"{time.monotonic() - t0:.1f}s; it may have reached the "
                f"server: {e}"
            ) from e
        self._raise_if_challenged(r, "basket.php")
        if r.status_code == 503:
            raise BasketTimeoutError(
                f"basket.php returned 503 for trackslevels={trackslevels[:80]!r} "
                f"after {time.monotonic() - t0:.1f}s; "
                f"body: {(r.text or '')[:200]!r}"
            )
        if r.status_code != 200:
            body = (r.text or "")[:200]
            raise BasketUpdateError(
                f"basket.php returned {r.status_code} for trackslevels="
                f"{trackslevels[:80]!r}; body: {body!r}"
            )

    def _poll_for_fresh_url(
        self,
        max_wait: float,
        poll_interval: float,
        target_index: int,
        trackslevels: str,
    ) -> tuple[str, bool]:
        """Poll until the server reports a render that is BOTH fresh (hash
        differs from the last download) AND identified as `target_index`.

        Freshness and identity are orthogonal gates and both are required:
        the hash stops a *stale* render being taken, the label stops a
        *fresh render of the wrong track* — the defect this method exists
        to close.

        Classification happens only on fresh-hash sightings. During normal
        polling the cart still holds the PREVIOUS track's render; judging
        those by label would flag every ordinary slow render as a mismatch
        and destroy the stall/mismatch distinction.

        Returns (url, verified): verified is True only on a label match.
        """
        deadline = time.monotonic() + max_wait
        attempt = 0
        last_seen_url = None
        mismatch_label = None
        rebasket_sent = False
        warned_unknown = False
        poll_failures = 0
        last_poll_error = None
        no_url_body = None

        while True:
            attempt += 1
            # One failed poll is not a failed render: keep polling to the
            # deadline (the render may still land).
            try:
                url = self._begin_download_url()
                no_url_body = None if url else self._last_begin_body
            except DirectAPIRequestError as e:
                poll_failures += 1
                last_poll_error = e
                url = None
            if url:
                last_seen_url = url
                this_hash = url_hash(url)
                is_fresh = (
                    self._last_hash is None or this_hash != self._last_hash
                )
                if is_fresh:
                    label = extract_track_label(url)
                    identified = identify_track(label, self.mixer_tracks)

                    if identified == target_index:
                        self.label_verified += 1
                        return url, True

                    if identified is not None:
                        # Fresh render of a DIFFERENT track — the bug.
                        mismatch_label = label
                        if not rebasket_sent:
                            logger.warning(
                                f"server rendered {label!r} but "
                                f"{self._target_name(target_index)!r} was "
                                f"requested — re-issuing basket.php"
                            )
                            self._call_basket(trackslevels)
                            rebasket_sent = True
                    elif label is not None:
                        # Parsed, but names no known track: format drift.
                        # An identical filename means identical cart
                        # content, so keep waiting.
                        if extract_filename(url) != self._last_filename:
                            self._warn_unverified(warned_unknown, label)
                            warned_unknown = True
                            self.label_unverified += 1
                            return url, False
                    else:
                        # No label at all — legacy/unknown filename shape.
                        # Fall back to hash-only (previous behaviour).
                        self._warn_unverified(warned_unknown, None)
                        warned_unknown = True
                        self.label_unverified += 1
                        return url, False

            if time.monotonic() >= deadline:
                # Record what we last saw, so the NEXT track cannot mistake
                # this render for a fresh one on the fallback path.
                if last_seen_url:
                    self._last_hash = url_hash(last_seen_url)
                if mismatch_label:
                    raise TrackMismatchError(
                        f"server kept rendering {mismatch_label!r} when "
                        f"{self._target_name(target_index)!r} was requested "
                        f"({attempt} polls, {max_wait}s); refusing to save "
                        f"wrong-track audio"
                    )
                if poll_failures:
                    raise DirectAPIRequestError(
                        f"{poll_failures} of {attempt} polls failed; "
                        f"last: {last_poll_error}"
                    )
                detail = (
                    f"; last response had no MP3 URL, body: {no_url_body!r}"
                    if no_url_body is not None else ""
                )
                raise MixGenTimeout(
                    f"begin_download.html did not return a fresh hash within "
                    f"{max_wait}s ({attempt} polls); last_url={last_seen_url!r}"
                    f"{detail}"
                )
            if poll_interval > 0:
                time.sleep(poll_interval)

    def _target_name(self, target_index: int) -> str:
        for track in self.mixer_tracks:
            if track.index == target_index:
                return track.description
        return f"index {target_index}"

    def _warn_unverified(self, already_warned: bool, label: Optional[str]) -> None:
        if already_warned:
            return
        detail = (
            f"label {label!r} matches no known track"
            if label else "filename carries no track label"
        )
        logger.warning(
            f"track identity unverified ({detail}) — falling back to "
            f"hash-only freshness check"
        )

    def _fetch_mp3_with_retry(
        self,
        url: str,
        dest: Path,
        max_attempts: int,
        backoff: float,
    ) -> int:
        last_err: Optional[Exception] = None
        for attempt in range(1, max_attempts + 1):
            try:
                return self._fetch_mp3(url, dest)
            except MP3FetchError as e:
                last_err = e
                if attempt < max_attempts:
                    sleep_s = backoff * (2 ** (attempt - 1))
                    logger.warning(
                        f"MP3 fetch attempt {attempt}/{max_attempts} failed: "
                        f"{e}; retrying in {sleep_s:.1f}s"
                    )
                    if sleep_s > 0:
                        time.sleep(sleep_s)
        raise MP3FetchError(
            f"MP3 fetch failed after {max_attempts} attempts: {last_err}"
        ) from last_err

    def _fetch_mp3(self, url: str, dest: Path) -> int:
        headers = {
            "Referer": "https://www.karaoke-version.com/",
            "Accept": "*/*",
        }
        # Write to a sibling .part file and rename only when complete:
        # re-runs skip any existing .mp3, so a truncated one left by an
        # interrupted run would never be re-fetched.
        part = dest.with_name(dest.name + ".part")
        deadline = time.monotonic() + MP3_TRANSFER_DEADLINE_S
        try:
            with self.session.get(
                url, headers=headers, stream=True, timeout=180
            ) as r:
                # An existing .part may be a finished track that reverted to
                # its temp name (docs/investigations/2026-12-19-finished-
                # tracks-reverted-to-temp-names.md): keep it, before anything
                # below can fail.
                if part.exists():
                    set_aside(part)
                if r.status_code != 200:
                    raise MP3FetchError(
                        f"CDN returned {r.status_code} for {url!r}"
                    )
                content_type = r.headers.get("Content-Type") or ""
                if "text/html" in content_type.lower():
                    if is_challenge_html(r.text):
                        raise BotChallengeError(
                            "MP3 fetch returned a Fastly bot challenge"
                        )
                    raise MP3FetchError(
                        f"CDN returned {content_type!r}, not audio, for {url!r}"
                    )
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    size = 0
                    with open(part, "wb") as f:
                        for chunk in r.iter_content(1 << 16):
                            f.write(chunk)
                            size += len(chunk)
                            if time.monotonic() > deadline:
                                raise MP3FetchError(
                                    f"transfer passed the "
                                    f"{MP3_TRANSFER_DEADLINE_S:.0f}s deadline "
                                    f"after {size} bytes"
                                )
                    self._check_mp3_body(r, part, size, url)
                    os.replace(part, dest)
                finally:
                    part.unlink(missing_ok=True)
                return size
        except (MP3FetchError, BotChallengeError):
            raise
        except Exception as e:
            raise MP3FetchError(f"fetching {url!r} failed: {e}") from e

    @staticmethod
    def _check_mp3_body(r, part: Path, size: int, url: str) -> None:
        """Raise MP3FetchError unless `part` holds a whole MP3."""
        if size == 0:
            raise MP3FetchError(f"empty body for {url!r}")
        expected = r.headers.get("Content-Length")
        if expected is not None and not r.headers.get("Content-Encoding"):
            if int(expected) != size:
                raise MP3FetchError(
                    f"short read: got {size} of {expected} bytes for {url!r}"
                )
        if size < MIN_TRACK_BYTES:
            raise MP3FetchError(
                f"body of {size} bytes is too small for a track, for {url!r}"
            )
        with open(part, "rb") as f:
            head = f.read(3)
        if not has_mp3_header(head):
            raise MP3FetchError(
                f"body does not start with an MP3 header ({head!r}) for {url!r}"
            )
