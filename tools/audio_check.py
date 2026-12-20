#!/usr/bin/env python3
"""Check that downloaded tracks hold the right audio.

Two modes:

  match NEW_DIR REF_DIR   Compare each track in NEW_DIR with every track in
                          REF_DIR (e.g. a smoke run's scratch folder against
                          the user's finished folder). A track fails when a
                          differently named reference matches it better than
                          its own name does (WRONG), its own score is below
                          MIN_OWN_SCORE (LOW), it or its reference is silent
                          (SILENT), its length differs (LENGTH), or it has no
                          reference (NO_REFERENCE); a reference track with no
                          counterpart in NEW_DIR fails too (MISSING).
  dupes FOLDER            Flag pairs of tracks in one folder whose audio is
                          the same or nearly the same.

Exit code 0 = PASS, 1 = FAIL, 2 = usage or decode error (including two files
whose names normalise the same, and `dupes` on fewer than two files).

Method (docs/investigations/2026-10-13-basket-503-shifted-audio.md
§ "Diagnostic recipe"): decode to mono 4 kHz PCM with ffmpeg, take a 50 ms
RMS loudness envelope, compare with Pearson correlation. Two renders of the
same track only agree on the envelope, not sample by sample; the same render
served twice agrees on both (docs/investigations/2026-07-30-wrong-track-audio.md).

Limits:
- The envelope can't separate near-identical parts (a riff L/R pair
  correlated 0.994). `match` reports such near-ties as AMBIGUOUS instead
  of passing them silently; check those by ear or against the server label.
- MIN_OWN_SCORE is provisional: how closely a fresh render matches an
  earlier download is not yet measured (docs/validation/smoke-test-recipe.md
  § "Audio check"). A timing offset between renders lowers the score (a
  30 ms shift took a drum track to ~0.65 in review).
- `dupes` only sees a shift where neighbouring tracks came from different
  download paths. A fully shifted folder has no duplicates: use `match`.

Pure Python plus ffmpeg on PATH (the venv has no numpy).
"""

import argparse
import math
import re
import statistics
import subprocess
import sys
from array import array
from dataclasses import dataclass, field
from pathlib import Path

SAMPLE_RATE = 4000
ENVELOPE_WINDOW_S = 0.05
DUPLICATE_THRESHOLD = 0.95  # envelope correlation that flags a pair
IDENTICAL_THRESHOLD = 0.9  # sample-level correlation of the same render served twice
AMBIGUITY_MARGIN = 0.01  # another name this close to a track's own score is a near-tie
MIN_OWN_SCORE = 0.5  # provisional floor for a track against its own reference
LENGTH_TOLERANCE_S = 1.0  # a longer length difference means truncated or different audio


class DecodeError(Exception):
    """ffmpeg could not decode a file."""


class NameCollision(Exception):
    """Two files in one folder normalise to the same track name."""


class UsageError(Exception):
    """Bad folders or too few files to check."""


def normalise_name(filename):
    """Track name for matching across download paths (legacy names use spaces
    where direct-API names may use `_`/`-`)."""
    stem = re.sub(r"\.mp3$", "", filename, flags=re.IGNORECASE)
    return " ".join(re.sub(r"[_\-]", " ", stem).lower().split())


def decode(path):
    """Decode an audio file to mono 16-bit samples at SAMPLE_RATE."""
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
    )
    if result.returncode != 0:
        raise DecodeError(f"{path}: {result.stderr.decode(errors='replace').strip()}")
    samples = array("h")
    samples.frombytes(result.stdout[: len(result.stdout) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tolist()


def envelope(samples):
    """RMS loudness per ENVELOPE_WINDOW_S window (a trailing partial window is dropped)."""
    window = int(SAMPLE_RATE * ENVELOPE_WINDOW_S)
    return [
        math.sqrt(math.fsum(s * s for s in samples[i : i + window]) / window)
        for i in range(0, len(samples) - window + 1, window)
    ]


def pearson(xs, ys):
    """Pearson correlation over the shorter length; 0.0 when either side is flat."""
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    try:
        return statistics.correlation(xs[:n], ys[:n])
    except statistics.StatisticsError:
        return 0.0


def _is_flat(env):
    return len(env) < 2 or max(env) == min(env)


def _by_normalised_name(names, folder_label):
    by_norm = {}
    for name in sorted(names):
        key = normalise_name(name)
        if key in by_norm:
            raise NameCollision(
                f"{folder_label}: {by_norm[key]} and {name} are the same track name"
            )
        by_norm[key] = name
    return by_norm


@dataclass
class MatchRow:
    name: str
    status: str  # OK, AMBIGUOUS | WRONG, LOW, SILENT, LENGTH, NO_REFERENCE, MISSING
    own_score: float | None = None
    best_match: str | None = None
    best_score: float | None = None


@dataclass
class MatchReport:
    rows: list = field(default_factory=list)

    @property
    def ok(self):
        return all(r.status in ("OK", "AMBIGUOUS") for r in self.rows)

    @property
    def ambiguous(self):
        return [r.name for r in self.rows if r.status == "AMBIGUOUS"]


def match_tracks(new_envelopes, ref_envelopes):
    """Classify each new track against the reference tracks by envelope.

    Raises NameCollision when two names in one folder normalise the same.
    """
    _by_normalised_name(new_envelopes, "new folder")
    ref_by_norm = _by_normalised_name(ref_envelopes, "reference folder")
    length_tolerance = LENGTH_TOLERANCE_S / ENVELOPE_WINDOW_S
    report = MatchReport()
    matched_refs = set()
    for name in sorted(new_envelopes):
        env = new_envelopes[name]
        own = ref_by_norm.get(normalise_name(name))
        if own is None:
            report.rows.append(MatchRow(name, "NO_REFERENCE"))
            continue
        matched_refs.add(own)
        own_env = ref_envelopes[own]
        if _is_flat(env) or _is_flat(own_env):
            report.rows.append(MatchRow(name, "SILENT", best_match=own))
            continue
        if abs(len(env) - len(own_env)) > length_tolerance:
            report.rows.append(MatchRow(name, "LENGTH", best_match=own))
            continue
        own_score = pearson(env, own_env)
        others = {ref: pearson(env, e) for ref, e in ref_envelopes.items() if ref != own}
        rival = max(others, key=others.get) if others else None
        if rival is not None and others[rival] > own_score:
            row = MatchRow(name, "WRONG", own_score, rival, others[rival])
        elif own_score < MIN_OWN_SCORE:
            row = MatchRow(name, "LOW", own_score, own, own_score)
        elif rival is not None and others[rival] >= own_score - AMBIGUITY_MARGIN:
            row = MatchRow(name, "AMBIGUOUS", own_score, rival, others[rival])
        else:
            row = MatchRow(name, "OK", own_score, own, own_score)
        report.rows.append(row)
    for ref in sorted(set(ref_envelopes) - matched_refs):
        report.rows.append(MatchRow(ref, "MISSING"))
    return report


@dataclass
class DuplicatePair:
    first: str
    second: str
    envelope_score: float
    sample_score: float
    kind: str  # IDENTICAL (same render twice) or SIMILAR (same shape, e.g. a shift or L/R parts)


def find_duplicates(samples_by_name):
    """Pairs whose envelopes correlate above DUPLICATE_THRESHOLD."""
    names = sorted(samples_by_name)
    envelopes = {name: envelope(samples_by_name[name]) for name in names}
    pairs = []
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            env_score = pearson(envelopes[first], envelopes[second])
            if env_score <= DUPLICATE_THRESHOLD:
                continue
            sample_score = pearson(samples_by_name[first], samples_by_name[second])
            kind = "IDENTICAL" if sample_score > IDENTICAL_THRESHOLD else "SIMILAR"
            pairs.append(DuplicatePair(first, second, env_score, sample_score, kind))
    return pairs


def _mp3s(folder):
    """MP3s in a folder, skipping hidden files (e.g. macOS `._` AppleDouble files)."""
    return sorted(
        p
        for p in Path(folder).iterdir()
        if p.suffix.lower() == ".mp3" and not p.name.startswith(".")
    )


def _fmt(score):
    return "  -   " if score is None else f"{score:6.3f}"


def _run_match(new_dir, ref_dir):
    new_dir, ref_dir = Path(new_dir), Path(ref_dir)
    for folder in (new_dir, ref_dir):
        if not folder.is_dir():
            raise UsageError(f"not a folder: {folder}")
    if new_dir.resolve() == ref_dir.resolve():
        raise UsageError("NEW_DIR and REF_DIR are the same folder")
    new_files, ref_files = _mp3s(new_dir), _mp3s(ref_dir)
    if not new_files:
        print(f"FAIL: no .mp3 files in {new_dir}")
        return 1
    new = {p.name: envelope(decode(p)) for p in new_files}
    ref = {p.name: envelope(decode(p)) for p in ref_files}
    report = match_tracks(new, ref)
    print(f"{len(new)} new track(s), {len(ref)} reference track(s)")
    print(f"{'status':<13}{'own':>7}{'best':>8}  track -> best match")
    for r in report.rows:
        print(
            f"{r.status:<13}{_fmt(r.own_score):>7}{_fmt(r.best_score):>8}  "
            f"{r.name} -> {r.best_match or '-'}"
        )
    verdict = "PASS" if report.ok else "FAIL"
    note = f" ({len(report.ambiguous)} ambiguous: check by ear)" if report.ambiguous else ""
    print(f"{verdict}: {len(report.rows)} tracks{note}")
    return 0 if report.ok else 1


def _run_dupes(folder):
    files = _mp3s(folder)
    if len(files) < 2:
        raise UsageError(f"need at least 2 .mp3 files to compare, found {len(files)} in {folder}")
    pairs = find_duplicates({p.name: decode(p) for p in files})
    for p in pairs:
        print(
            f"{p.kind:<10} envelope {p.envelope_score:.3f}  samples {p.sample_score:.3f}  "
            f"{p.first} <-> {p.second}"
        )
    print("PASS: no duplicates" if not pairs else f"FAIL: {len(pairs)} pair(s)")
    return 1 if pairs else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    m = sub.add_parser("match", help="compare NEW_DIR's tracks with REF_DIR's")
    m.add_argument("new_dir")
    m.add_argument("ref_dir")
    d = sub.add_parser("dupes", help="flag duplicate audio within FOLDER")
    d.add_argument("folder")
    args = parser.parse_args(argv)
    try:
        if args.mode == "match":
            return _run_match(args.new_dir, args.ref_dir)
        return _run_dupes(args.folder)
    except (DecodeError, NameCollision, UsageError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
