"""Comprehensive final statistics reporting for karaoke automation"""

import json
import logging
import time
from typing import Any, Dict


class StatsReporter:
    """Track and report comprehensive statistics across all songs and tracks"""
    
    def __init__(self):
        """Initialize stats reporter"""
        self.session_start_time = time.time()
        self.songs_data = []
        self.total_tracks_attempted = 0
        self.total_tracks_completed = 0
        self.total_tracks_failed = 0
        self.total_download_time = 0
        self.errors_encountered = []
        
    def start_song(self, song_name: str, song_url: str, track_count: int):
        """Record the start of a new song processing"""
        song_data = {
            'name': song_name,
            'url': song_url,
            'start_time': time.time(),
            'end_time': None,
            'track_count': track_count,
            'tracks': [],
            'completed_tracks': 0,
            'failed_tracks': 0,
            'total_download_time': 0,
            'status': 'in_progress'
        }
        self.songs_data.append(song_data)
        logging.info(f"📊 Stats: Started tracking song '{song_name}' with {track_count} tracks")
        
    def record_track_start(self, song_name: str, track_name: str, track_index: int):
        """Record the start of a track download.

        A track already in this song (a retry, or a fallback to the browser
        path) reuses its entry: one entry per track, so retries don't count
        as extra attempts and a later outcome replaces an earlier one.
        """
        song_data = self._get_current_song_data(song_name)
        if not song_data:
            return
        track_data = self._get_track_data(song_data, track_name)
        if track_data:
            self._clear_outcome(song_data, track_data)
            track_data['start_time'] = time.time()
            track_data['end_time'] = None
            track_data['download_time'] = 0
            track_data['status'] = 'in_progress'
            return
        self._new_track_entry(song_data, track_name, track_index)

    def _new_track_entry(self, song_data, track_name, track_index):
        track_data = {
            'name': track_name,
            'index': track_index,
            'start_time': time.time(),
            'end_time': None,
            'status': 'in_progress',
            'download_time': 0,
            'error_message': None,
            'file_size': 0
        }
        song_data['tracks'].append(track_data)
        self.total_tracks_attempted += 1
        return track_data

    def _clear_outcome(self, song_data, track_data):
        """Undo a track's recorded outcome (counters, time, errors) so a
        new outcome can replace it."""
        status = track_data['status']
        if status not in ('completed', 'failed'):
            return
        if status == 'completed':
            song_data['completed_tracks'] -= 1
            self.total_tracks_completed -= 1
        else:
            song_data['failed_tracks'] -= 1
            self.total_tracks_failed -= 1
        song_data['total_download_time'] -= track_data['download_time']
        self.total_download_time -= track_data['download_time']
        self.errors_encountered = [
            e for e in self.errors_encountered
            if not (e['song'] == song_data['name'] and e['track'] == track_data['name'])
        ]
        track_data['status'] = 'in_progress'

    def record_track_completion(self, song_name: str, track_name: str, success: bool, 
                              error_message: str = None, file_size: int = 0):
        """Record the completion of a track download"""
        song_data = self._get_current_song_data(song_name)
        track_data = self._get_track_data(song_data, track_name) if song_data else None
        
        if track_data:
            self._clear_outcome(song_data, track_data)
            track_data['end_time'] = time.time()
            track_data['download_time'] = track_data['end_time'] - track_data['start_time']
            track_data['status'] = 'completed' if success else 'failed'
            track_data['error_message'] = error_message
            track_data['file_size'] = file_size
            
            # Update song-level stats
            if success:
                song_data['completed_tracks'] += 1
                self.total_tracks_completed += 1
            else:
                song_data['failed_tracks'] += 1
                self.total_tracks_failed += 1
                if error_message:
                    self.errors_encountered.append({
                        'song': song_name,
                        'track': track_name,
                        'error': error_message,
                        'timestamp': time.time()
                    })
            
            song_data['total_download_time'] += track_data['download_time']
            self.total_download_time += track_data['download_time']
            
            logging.debug(f"📊 Stats: Track '{track_name}' {'completed' if success else 'failed'} "
                         f"in {track_data['download_time']:.1f}s")
    
    def finish_song(self, song_name: str):
        """Mark a song as completed and calculate final stats"""
        song_data = self._get_current_song_data(song_name)
        if song_data:
            song_data['end_time'] = time.time()
            song_data['total_time'] = song_data['end_time'] - song_data['start_time']
            
            song_data['status'] = self._song_status(song_data)

            logging.info(f"📊 Stats: Finished song '{song_name}' - "
                        f"{song_data['completed_tracks']}/{song_data['track_count']} tracks completed "
                        f"in {song_data['total_time']:.1f}s")
    
    def mark_track_failed(self, song_name: str, track_name: str, track_index: int,
                          error_message: str):
        """Final verdict for a track: failed (e.g. no .mp3 at the end of the
        run, or skipped after a direct-API cascade abort). Replaces any
        earlier outcome; the track's timing is left as it was."""
        song_data = self._get_current_song_data(song_name)
        if not song_data:
            return
        track_data = self._get_track_data(song_data, track_name)
        if not track_data:
            track_data = self._new_track_entry(song_data, track_name, track_index)
        self._clear_outcome(song_data, track_data)
        track_data['status'] = 'failed'
        track_data['error_message'] = error_message
        song_data['failed_tracks'] += 1
        self.total_tracks_failed += 1
        song_data['total_download_time'] += track_data['download_time']
        self.total_download_time += track_data['download_time']
        self.errors_encountered.append({
            'song': song_name,
            'track': track_name,
            'error': error_message,
            'timestamp': time.time()
        })

    def mark_song_failed(self, song_name: str, song_url: str, reason: str):
        """Record that a song could not be (fully) processed."""
        song_data = self._get_current_song_data(song_name)
        if not song_data:
            self.start_song(song_name, song_url, 0)
            song_data = self.songs_data[-1]
        song_data['song_failure'] = reason
        song_data['status'] = self._song_status(song_data)

    def _song_status(self, song_data) -> str:
        if song_data['completed_tracks'] == 0:
            return 'failed'
        if song_data['failed_tracks'] > 0 or song_data.get('song_failure'):
            return 'partial'
        return 'completed'

    def _refresh_song_statuses(self):
        """Statuses are recomputed at report time, so results recorded after
        a song finished (Tier 2 retries, the end-of-run check) count."""
        for song_data in self.songs_data:
            song_data['status'] = self._song_status(song_data)

    def generate_final_report(self) -> str:
        """Generate comprehensive final statistics report"""
        session_duration = time.time() - self.session_start_time
        self._refresh_song_statuses()
        
        # Calculate overall statistics
        total_songs = len(self.songs_data)
        completed_songs = sum(1 for s in self.songs_data if s['status'] == 'completed')
        partial_songs = sum(1 for s in self.songs_data if s['status'] == 'partial')
        failed_songs = sum(1 for s in self.songs_data if s['status'] == 'failed')
        
        success_rate = (self.total_tracks_completed / self.total_tracks_attempted * 100) if self.total_tracks_attempted > 0 else 0
        avg_track_time = (self.total_download_time / self.total_tracks_completed) if self.total_tracks_completed > 0 else 0
        
        # Build the report
        report_lines = []
        report_lines.append("🎉 KARAOKE AUTOMATION - FINAL STATISTICS REPORT")
        report_lines.append("=" * 80)
        
        # Session Overview
        report_lines.append("\n📊 SESSION OVERVIEW")
        report_lines.append("-" * 40)
        report_lines.append(f"⏱️  Total Session Time: {self._format_duration(session_duration)}")
        report_lines.append(f"🎵 Songs Processed: {total_songs}")
        report_lines.append(f"🎼 Tracks Attempted: {self.total_tracks_attempted}")
        report_lines.append(f"✅ Tracks Completed: {self.total_tracks_completed}")
        report_lines.append(f"❌ Tracks Failed: {self.total_tracks_failed}")
        report_lines.append(f"📈 Overall Success Rate: {success_rate:.1f}%")
        report_lines.append(f"⚡ Average Track Time: {avg_track_time:.1f}s")
        
        # Song Summary
        report_lines.append("\n🎵 SONG SUMMARY")
        report_lines.append("-" * 40)
        report_lines.append(f"✅ Fully Completed: {completed_songs}")
        report_lines.append(f"⚠️  Partially Completed: {partial_songs}")
        report_lines.append(f"❌ Failed: {failed_songs}")
        
        # Detailed Song Results
        report_lines.append("\n📋 DETAILED SONG RESULTS")
        report_lines.append("-" * 40)
        
        for song in self.songs_data:
            status_icon = {"completed": "✅", "partial": "⚠️", "failed": "❌"}.get(song['status'], "❓")
            song_duration = song.get('total_time', 0)
            
            report_lines.append(f"\n{status_icon} {song['name']}")
            report_lines.append(f"   📊 Tracks: {song['completed_tracks']}/{song['track_count']} completed")
            report_lines.append(f"   ⏱️  Time: {self._format_duration(song_duration)}")
            report_lines.append(f"   🔗 URL: {song['url']}")
            if song.get('song_failure'):
                report_lines.append(f"   ❌ Song failure: {song['song_failure']}")
            
            # Show failed tracks if any
            failed_tracks = [t for t in song['tracks'] if t['status'] == 'failed']
            if failed_tracks:
                report_lines.append("   ❌ Failed tracks:")
                for track in failed_tracks:
                    error_msg = track.get('error_message', 'Unknown error')
                    report_lines.append(f"      • {track['name']}: {error_msg}")
        
        # Error Summary
        if self.errors_encountered:
            report_lines.append("\n🚨 ERROR SUMMARY")
            report_lines.append("-" * 40)
            
            # Group errors by type
            error_types = {}
            for error in self.errors_encountered:
                error_msg = error['error']
                if error_msg in error_types:
                    error_types[error_msg] += 1
                else:
                    error_types[error_msg] = 1
            
            for error_msg, count in sorted(error_types.items(), key=lambda x: x[1], reverse=True):
                report_lines.append(f"❌ {error_msg}: {count} occurrences")
        
        # Final Summary
        report_lines.append("\n🎯 FINAL SUMMARY")
        report_lines.append("-" * 40)
        
        report_lines.append(f"📊 {self.total_tracks_completed}/{self.total_tracks_attempted} tracks successfully downloaded")
        report_lines.append(f"⏱️  Total session completed in {self._format_duration(session_duration)}")
        
        return "\n".join(report_lines)
    
    def save_detailed_report(self, output_file: str = "automation_stats.json"):
        """Save detailed statistics to JSON file"""
        try:
            self._refresh_song_statuses()
            stats_data = {
                'session_metadata': {
                    'start_time': self.session_start_time,
                    'end_time': time.time(),
                    'duration': time.time() - self.session_start_time,
                    'total_tracks_attempted': self.total_tracks_attempted,
                    'total_tracks_completed': self.total_tracks_completed,
                    'total_tracks_failed': self.total_tracks_failed,
                    'success_rate': (self.total_tracks_completed / self.total_tracks_attempted * 100) if self.total_tracks_attempted > 0 else 0,
                    'total_download_time': self.total_download_time
                },
                'songs': self.songs_data,
                'errors': self.errors_encountered
            }
            
            with open(output_file, 'w') as f:
                json.dump(stats_data, f, indent=2, default=str)
            
            logging.info(f"📊 Detailed statistics saved to: {output_file}")
            return True
            
        except Exception as e:
            logging.error(f"Failed to save statistics report: {e}")
            return False
    
    def _get_current_song_data(self, song_name: str) -> Dict[str, Any]:
        """Get the data for the current song"""
        for song in reversed(self.songs_data):  # Search from most recent
            if song['name'] == song_name:
                return song
        return None
    
    def _get_track_data(self, song_data: Dict[str, Any], track_name: str) -> Dict[str, Any]:
        """Get the data for a specific track within a song"""
        if not song_data:
            return None
        for track in reversed(song_data['tracks']):  # Search from most recent
            if track['name'] == track_name:
                return track
        return None
    
    def _format_duration(self, seconds: float) -> str:
        """Format duration in seconds to human-readable format"""
        if seconds < 60:
            return f"{seconds:.1f}s"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            remaining_seconds = seconds % 60
            return f"{minutes}m {remaining_seconds:.1f}s"
        else:
            hours = int(seconds // 3600)
            remaining_minutes = int((seconds % 3600) // 60)
            remaining_seconds = seconds % 60
            return f"{hours}h {remaining_minutes}m {remaining_seconds:.1f}s"