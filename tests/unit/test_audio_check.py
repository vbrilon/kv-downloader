"""Tests for tools/audio_check.py (audio identity checks for downloaded tracks).

Method and limits: docs/investigations/2026-10-13-basket-503-shifted-audio.md
§ "Diagnostic recipe" and docs/investigations/2026-07-30-wrong-track-audio.md
§ "Gotchas worth remembering".
"""

import math
import random
import shutil
import subprocess

import pytest

from tools import audio_check as ac

RATE = ac.SAMPLE_RATE


def burst_signal(seed, seconds=6.0, noise_seed=None):
    """Noise whose loudness follows an on/off pattern chosen by `seed`.

    `noise_seed` changes only the sample-level noise, keeping the loudness
    shape: a stand-in for a fresh MP3 render of the same track.
    """
    levels = random.Random(seed)
    noise = random.Random(seed if noise_seed is None else noise_seed + 10_000)
    window = int(RATE * 0.25)
    out = []
    for _ in range(int(seconds / 0.25)):
        level = levels.choice([0, 0, 2000, 8000])
        out.extend(int(noise.gauss(0, 1) * level) for _ in range(window))
    return out


class TestNormaliseName:
    def test_separators_and_case_are_ignored(self):
        assert ac.normalise_name("Lead_Electric-Guitar.mp3") == "lead electric guitar"
        assert ac.normalise_name("Lead Electric  Guitar.MP3") == "lead electric guitar"


class TestEnvelopeAndCorrelation:
    def test_envelope_is_rms_per_window(self):
        window = int(RATE * ac.ENVELOPE_WINDOW_S)
        samples = [3] * window + [-4] * window
        assert ac.envelope(samples) == pytest.approx([3.0, 4.0])

    def test_pearson_identical_and_opposite(self):
        xs = [1.0, 2.0, 3.0, 5.0]
        assert ac.pearson(xs, xs) == pytest.approx(1.0)
        assert ac.pearson(xs, [-x for x in xs]) == pytest.approx(-1.0)

    def test_pearson_truncates_to_shorter_and_handles_flat_input(self):
        assert ac.pearson([1.0, 2.0, 3.0], [1.0, 2.0, 3.0, 99.0]) == pytest.approx(1.0)
        assert ac.pearson([0.0, 0.0, 0.0], [1.0, 2.0, 3.0]) == 0.0

    def test_rerender_matches_on_envelope_not_samples(self):
        """The documented property the tool relies on (2026-07-30 doc)."""
        a = burst_signal(1)
        b = burst_signal(1, noise_seed=7)
        assert ac.pearson(ac.envelope(a), ac.envelope(b)) > 0.95
        assert abs(ac.pearson(a, b)) < 0.2


class TestMatchTracks:
    def env(self, seed):
        return ac.envelope(burst_signal(seed))

    def test_each_track_matching_its_own_name_passes(self):
        new = {"Bass.mp3": self.env(1), "Drum Kit.mp3": self.env(2)}
        ref = {"Bass.mp3": self.env(1), "Drum_Kit.mp3": self.env(2)}
        report = ac.match_tracks(new, ref)
        assert report.ok
        assert [r.status for r in report.rows] == ["OK", "OK"]

    def test_track_holding_another_tracks_audio_fails(self):
        new = {"Bass.mp3": self.env(2), "Drum Kit.mp3": self.env(2)}
        ref = {"Bass.mp3": self.env(1), "Drum Kit.mp3": self.env(2)}
        report = ac.match_tracks(new, ref)
        assert not report.ok
        bass = next(r for r in report.rows if r.name == "Bass.mp3")
        assert bass.status == "WRONG"
        assert bass.best_match == "Drum Kit.mp3"

    def test_track_missing_from_reference_fails(self):
        report = ac.match_tracks({"Bass.mp3": self.env(1)}, {"Piano.mp3": self.env(3)})
        assert not report.ok
        assert report.rows[0].status == "NO_REFERENCE"

    def test_near_tie_with_another_name_is_ambiguous_not_ok(self):
        base = self.env(1)
        rng = random.Random(5)
        nearly = [v + rng.gauss(0, 50) for v in base]  # correlates ~0.9998
        new = {"Riff L.mp3": base, "Riff R.mp3": nearly}
        ref = {"Riff L.mp3": base, "Riff R.mp3": nearly}
        report = ac.match_tracks(new, ref)
        assert report.rows[0].status == "AMBIGUOUS"
        assert report.ok  # reported, not failed: the envelope can't separate these
        assert report.ambiguous == ["Riff L.mp3", "Riff R.mp3"]


class TestMatchTracksAbsoluteChecks:
    """False passes found in review: relative ranking alone isn't enough."""

    def env(self, seed, seconds=6.0):
        return ac.envelope(burst_signal(seed, seconds=seconds))

    def test_silent_track_fails(self):
        report = ac.match_tracks({"Bass.mp3": [0.0] * 120}, {"Bass.mp3": self.env(1)})
        assert report.rows[0].status == "SILENT"
        assert not report.ok

    def test_silent_reference_fails(self):
        report = ac.match_tracks({"Bass.mp3": self.env(1)}, {"Bass.mp3": [0.0] * 120})
        assert report.rows[0].status == "SILENT"
        assert not report.ok

    def test_low_own_score_fails_even_with_no_rivals(self):
        report = ac.match_tracks({"Bass.mp3": self.env(2)}, {"Bass.mp3": self.env(1)})
        assert report.rows[0].status == "LOW"
        assert not report.ok

    def test_truncated_track_fails(self):
        full = self.env(1, seconds=6.0)
        cut = full[: len(full) // 2]
        report = ac.match_tracks({"Bass.mp3": cut}, {"Bass.mp3": full})
        assert report.rows[0].status == "LENGTH"
        assert not report.ok

    def test_reference_track_missing_from_new_fails(self):
        report = ac.match_tracks(
            {"Bass.mp3": self.env(1)}, {"Bass.mp3": self.env(1), "Piano.mp3": self.env(3)}
        )
        missing = [r for r in report.rows if r.status == "MISSING"]
        assert [r.name for r in missing] == ["Piano.mp3"]
        assert not report.ok

    def test_colliding_normalised_names_raise(self):
        with pytest.raises(ac.NameCollision, match="bass_.mp3"):
            ac.match_tracks(
                {"Bass.mp3": self.env(1)}, {"Bass.mp3": self.env(1), "bass_.mp3": self.env(2)}
            )
        with pytest.raises(ac.NameCollision):
            ac.match_tracks(
                {"Bass.mp3": self.env(1), "Bass_.mp3": self.env(1)}, {"Bass.mp3": self.env(1)}
            )


class TestFindDuplicates:
    def test_same_render_twice_is_identical(self):
        a = burst_signal(1)
        pairs = ac.find_duplicates({"A.mp3": a, "B.mp3": list(a), "C.mp3": burst_signal(3)})
        assert [(p.first, p.second, p.kind) for p in pairs] == [("A.mp3", "B.mp3", "IDENTICAL")]

    def test_same_shape_different_samples_is_similar(self):
        a = burst_signal(1)
        b = burst_signal(1, noise_seed=7)
        pairs = ac.find_duplicates({"A.mp3": a, "B.mp3": b})
        assert [p.kind for p in pairs] == ["SIMILAR"]

    def test_distinct_tracks_produce_no_pairs(self):
        assert ac.find_duplicates({"A.mp3": burst_signal(1), "B.mp3": burst_signal(2)}) == []


class TestDecode:
    def test_ffmpeg_failure_raises(self, tmp_path, monkeypatch):
        def fake_run(*args, **kwargs):
            return subprocess.CompletedProcess(args, 1, stdout=b"", stderr=b"bad file")

        monkeypatch.setattr(ac.subprocess, "run", fake_run)
        with pytest.raises(ac.DecodeError, match="bad file"):
            ac.decode(tmp_path / "x.mp3")

    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
    def test_decodes_a_real_file(self, tmp_path):
        path = tmp_path / "tone.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                str(path),
            ],
            check=True,
        )
        samples = ac.decode(path)
        assert abs(len(samples) - RATE) <= RATE * 0.05
        peak = max(abs(s) for s in samples)
        assert peak > 1000
        assert math.isclose(len(ac.envelope(samples)), 1 / ac.ENVELOPE_WINDOW_S, abs_tol=1)


class TestCli:
    def test_match_exit_code_reflects_result(self, tmp_path, monkeypatch, capsys):
        new_dir, ref_dir = tmp_path / "new", tmp_path / "ref"
        new_dir.mkdir()
        ref_dir.mkdir()
        for d, names in ((new_dir, ["Bass.mp3"]), (ref_dir, ["Bass.mp3", "Piano.mp3"])):
            for n in names:
                (d / n).write_bytes(b"")
        signals = {
            str(new_dir / "Bass.mp3"): burst_signal(3),
            str(ref_dir / "Bass.mp3"): burst_signal(1),
            str(ref_dir / "Piano.mp3"): burst_signal(3),
        }
        monkeypatch.setattr(ac, "decode", lambda p: signals[str(p)])
        assert ac.main(["match", str(new_dir), str(ref_dir)]) == 1
        assert "WRONG" in capsys.readouterr().out

    def test_dupes_with_fewer_than_two_files_is_an_error(self, tmp_path, monkeypatch):
        (tmp_path / "A.mp3").write_bytes(b"")
        monkeypatch.setattr(ac, "decode", lambda p: burst_signal(1))
        assert ac.main(["dupes", str(tmp_path)]) == 2

    def test_hidden_files_are_ignored(self, tmp_path, monkeypatch):
        for n in ("A.mp3", "B.mp3", "._A.mp3"):
            (tmp_path / n).write_bytes(b"")
        signals = {"A.mp3": burst_signal(1), "B.mp3": burst_signal(2)}
        monkeypatch.setattr(ac, "decode", lambda p: signals[p.name])
        assert ac.main(["dupes", str(tmp_path)]) == 0

    def test_match_same_folder_twice_is_an_error(self, tmp_path):
        (tmp_path / "A.mp3").write_bytes(b"")
        assert ac.main(["match", str(tmp_path), str(tmp_path)]) == 2

    def test_match_missing_reference_folder_is_an_error_before_decoding(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "A.mp3").write_bytes(b"")

        def no_decode(p):
            raise AssertionError("decoded before checking folders")

        monkeypatch.setattr(ac, "decode", no_decode)
        assert ac.main(["match", str(tmp_path), str(tmp_path / "nope")]) == 2

    def test_match_name_collision_is_an_error(self, tmp_path, monkeypatch):
        new_dir, ref_dir = tmp_path / "new", tmp_path / "ref"
        new_dir.mkdir()
        ref_dir.mkdir()
        (new_dir / "Bass.mp3").write_bytes(b"")
        (ref_dir / "Bass.mp3").write_bytes(b"")
        (ref_dir / "bass_.mp3").write_bytes(b"")
        monkeypatch.setattr(ac, "decode", lambda p: burst_signal(1))
        assert ac.main(["match", str(new_dir), str(ref_dir)]) == 2

    def test_dupes_exit_code_reflects_result(self, tmp_path, monkeypatch):
        (tmp_path / "A.mp3").write_bytes(b"")
        (tmp_path / "B.mp3").write_bytes(b"")
        monkeypatch.setattr(ac, "decode", lambda p: burst_signal(1))
        assert ac.main(["dupes", str(tmp_path)]) == 1
