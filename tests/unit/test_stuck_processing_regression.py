#!/usr/bin/env python3
"""
Regression Test for "Stuck in Processing" Issue

The original bug: a fast (headless) download landed before the completion
monitor took its folder snapshot, so the monitor treated it as "already
there", waited for a NEW file that never came, and hung in "processing".

It was first fixed by also accepting any snapshot file with a raw
`Custom_Backing_Track` name. Phase 4 step 1 (F8) removes that clause and
fixes the cause instead: `download_current_mix` takes the snapshot BEFORE
the click, so this click's download is always new however fast it lands,
and files that were there before the click are never taken (they may be
another track's late file). Plan:
docs/plans/2026-12-20-phase4-step1-browser-correctness.md.
"""

import shutil
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from packages.di.adapters import FileManagerAdapter
from packages.download_management.download_manager import DownloadManager
from packages.file_operations.file_manager import FileManager

RAW_BASS = "Test_Song(Bass_Custom_Backing_Track).mp3"


class TestStuckProcessingRegression(TestCase):
    """A download that lands before monitoring starts is still found."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.song_folder = self.temp_dir / "Test_Song"
        self.song_folder.mkdir()
        self.dm = DownloadManager(
            driver=Mock(), wait=Mock(), progress_tracker=Mock(),
            file_manager=FileManagerAdapter(FileManager()),
            chrome_manager=Mock(), stats_reporter=Mock(),
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_fast_download_after_pre_click_snapshot_is_found(self):
        """Headless case: the file lands before the monitor's first scan,
        but after the pre-click snapshot, so it is new."""
        snapshot = self.dm._get_initial_file_snapshot(self.song_folder)
        (self.song_folder / RAW_BASS).write_text("instant download")

        found = self.dm._find_new_completed_files(self.song_folder, "Bass", snapshot)

        self.assertEqual([p.name for p in found], [RAW_BASS])

    def test_file_present_before_click_is_not_taken(self):
        """A raw file already there before the click is not this click's
        download (it can be another track's late file)."""
        (self.song_folder / RAW_BASS).write_text("left over")
        snapshot = self.dm._get_initial_file_snapshot(self.song_folder)

        found = self.dm._find_new_completed_files(self.song_folder, "Bass", snapshot)

        self.assertEqual(found, [])

    def test_clean_files_in_snapshot_are_not_reprocessed(self):
        (self.song_folder / "Bass.mp3").write_text("already renamed")
        snapshot = self.dm._get_initial_file_snapshot(self.song_folder)
        (self.song_folder / RAW_BASS).write_text("new download")

        found = self.dm._find_new_completed_files(self.song_folder, "Bass", snapshot)

        self.assertEqual([p.name for p in found], [RAW_BASS])

    def test_partial_download_is_not_complete(self):
        """A file with a Chrome `.crdownload` beside it is still downloading."""
        snapshot = self.dm._get_initial_file_snapshot(self.song_folder)
        (self.song_folder / RAW_BASS).write_text("partial")
        (self.song_folder / (RAW_BASS + ".crdownload")).write_text("partial")

        found = self.dm._find_new_completed_files(self.song_folder, "Bass", snapshot)

        self.assertEqual(found, [])
