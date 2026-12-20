#!/usr/bin/env python3
"""Check that downloaded tracks hold the right audio.

Two modes:

  match NEW_DIR REF_DIR   Compare each track in NEW_DIR with every track in
                          REF_DIR (e.g. a smoke run's scratch folder against
                          the user's finished folder). A track fails when a
                          differently named reference matches it better than
                          its own name does.
  dupes FOLDER            Flag pairs of tracks in one folder whose audio is
                          the same or nearly the same.

Exit code 0 = PASS, 1 = FAIL, 2 = usage or decode error.

Method (docs/investigations/2026-10-13-basket-503-shifted-audio.md
§ "Diagnostic recipe"): decode to mono 4 kHz PCM with ffmpeg, take a 50 ms
RMS loudness envelope, compare with Pearson correlation. Two renders of the
same track only agree on the envelope, not sample by sample; the same render
served twice agrees on both (docs/investigations/2026-07-30-wrong-track-audio.md).

Limits:
- The envelope can't separate near-identical parts (a riff L/R pair
  correlated 0.994). `match` reports such near-ties as AMBIGUOUS instead
  of passing them silently; check those by ear or against the server label.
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


class DecodeError(Exception):
    """ffmpeg could not decode a file."""


def normalise_name(filename):
    """Track name for matching across download paths (legacy names use spaces
    where direct-API names may use `_`/`-`)."""
    stem = re.sub(r"\.mp3$", "", filename, flags=re.IGNORECASE)
    return " ".join(re.sub(r"[_\-]", " ", stem).lower().split())


def decode(path):
    """Decode an audio file to mono 16-bit samples at SAMPLE_RATE."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SAMPLE_RATE),
         "-f", "s16le", "-"],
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


@dataclass
class MatchRow:
    name: str
    status: str  # OK, AMBIGUOUS, WRONG, NO_REFERENCE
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
    """Classify each new track against the reference tracks by envelope."""
    ref_by_norm = {normalise_name(name): name for name in ref_envelopes}
    report = MatchReport()
    for name in sorted(new_envelopes):
        env = new_envelopes[name]
        own = ref_by_norm.get(normalise_name(name))
        if own is None:
            report.rows.append(MatchRow(name, "NO_REFERENCE"))
            continue
        scores = {ref: pearson(env, ref_env) for ref, ref_env in ref_envelopes.items()}
        own_score = scores[own]
        others = {ref: score for ref, score in scores.items() if ref != own}
        rival = max(others, key=others.get) if others else None
        rival_score = others[rival] if rival else -1.0
        if rival_score > own_score:
            status, best, best_score = "WRONG", rival, rival_score
        elif rival_score >= own_score - AMBIGUITY_MARGIN:
            status, best, best_score = "AMBIGUOUS", rival, rival_score
        else:
            status, best, best_score = "OK", own, own_score
        report.rows.append(MatchRow(name, status, own_score, best, best_score))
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
    return sorted(p for p in Path(folder).iterdir() if p.suffix.lower() == ".mp3")


def _fmt(score):
    return "  -   " if score is None else f"{score:6.3f}"


def _run_match(new_dir, ref_dir):
    new = {p.name: envelope(decode(p)) for p in _mp3s(new_dir)}
    ref = {p.name: envelope(decode(p)) for p in _mp3s(ref_dir)}
    if not new:
        print(f"No .mp3 files in {new_dir}")
        return 1
    report = match_tracks(new, ref)
    print(f"{'status':<13}{'own':>7}{'best':>8}  track -> best match")
    for r in report.rows:
        print(f"{r.status:<13}{_fmt(r.own_score):>7}{_fmt(r.best_score):>8}  "
              f"{r.name} -> {r.best_match or '-'}")
    verdict = "PASS" if report.ok else "FAIL"
    note = f" ({len(report.ambiguous)} ambiguous: check by ear)" if report.ambiguous else ""
    print(f"{verdict}: {len(report.rows)} tracks{note}")
    return 0 if report.ok else 1


def _run_dupes(folder):
    pairs = find_duplicates({p.name: decode(p) for p in _mp3s(folder)})
    for p in pairs:
        print(f"{p.kind:<10} envelope {p.envelope_score:.3f}  samples {p.sample_score:.3f}  "
              f"{p.first} <-> {p.second}")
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
    except (DecodeError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
