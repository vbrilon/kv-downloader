"""File management for karaoke automation - folders, downloads, cleanup"""

import logging
from pathlib import Path

from ..configuration import config as _config
from ..configuration.config import (
    FILE_MATCH_HIGH_RATIO,
    FILE_MATCH_MIN_RATIO,
)
from ..utils.track_files import set_aside


def _download_folder() -> Path:
    """Resolve the configured download root each call.

    Reading `_config.DOWNLOAD_FOLDER` rather than caching a module-level
    binding keeps tests honest: a `patch('packages.configuration.config.
    DOWNLOAD_FOLDER', tmpdir)` decorator now actually reroutes file ops to
    the temporary directory instead of the user's real download folder.
    """
    return Path(_config.DOWNLOAD_FOLDER)


class FileManager:
    """Handles file operations, folder management, and filename cleanup"""
    
    def __init__(self):
        self._audio_extensions = {'.mp3', '.aif', '.wav', '.m4a'}
        
    def _is_audio_file(self, filename_lower: str) -> bool:
        """Check if file is audio using pre-compiled patterns"""
        return any(filename_lower.endswith(ext) for ext in self._audio_extensions)
    
    def setup_song_folder(self, song_folder_name):
        """Create song-specific folder in downloads directory

        Args:
            song_folder_name (str): Name of the song folder to create

        Raises OSError when the folder can't be created; never falls back to
        the library root, where tracks would overwrite other songs' tracks.
        """
        try:
            base_download_folder = _download_folder()
            song_path = base_download_folder / song_folder_name

            song_path.mkdir(parents=True, exist_ok=True)

            logging.info(f"📁 Song folder ready: {song_path}")
            return song_path

        except OSError as e:
            logging.error(f"Error creating song folder: {e}")
            raise

    def cleanup_partial_downloads(self, song_folder_name):
        """Set aside every .crdownload in the song folder as `.leftover`.

        Never deleted: a finished track can revert to this name (see
        docs/investigations/2026-12-19-finished-tracks-reverted-to-temp-names.md),
        and left in place a live-looking .crdownload would fool the browser
        path's download detection. Completed .mp3 files are not touched —
        the orchestrator skips them per track.
        """
        try:
            song_path = _download_folder() / song_folder_name
            if not song_path.exists() or not song_path.is_dir():
                return
            set_aside_count = 0
            for child in list(song_path.iterdir()):
                if child.is_file() and child.suffix == '.crdownload':
                    try:
                        set_aside(child)
                        set_aside_count += 1
                    except Exception as e:
                        logging.warning(f"Could not set aside partial download {child.name}: {e}")
            if set_aside_count:
                logging.info(f"🧹 Set aside {set_aside_count} stale .crdownload file(s) in {song_folder_name}")
        except Exception as e:
            logging.warning(f"Error cleaning partial downloads in {song_folder_name}: {e}")

    def clean_downloaded_filename(self, file_path, track_name=None):
        """Remove '_Custom_Backing_Track' from downloaded filename and ensure single track identifier"""
        try:
            original_name = file_path.name
            new_name = original_name
            
            # Remove various forms of Custom_Backing_Track using regex for more robust matching
            import re
            
            # STEP 1: Remove all Custom_Backing_Track patterns
            # ORDER MATTERS: Most specific patterns first!
            patterns_to_remove = [
                r'\([^)]*_Custom_Backing_Track[^)]*\)',  # (Click_Custom_Backing_Track), (Drum_Kit_Custom_Backing_Track-1), etc.
                r'\(Custom_Backing_Track[^)]*\)',        # (Custom_Backing_Track), (Custom_Backing_Track-1), etc.
                r'_Custom_Backing_Track[^)]*\)',         # _Custom_Backing_Track), _Custom_Backing_Track-1)
                r'_Custom_Backing_Track',                # _Custom_Backing_Track
                r'Custom_Backing_Track',                 # Custom_Backing_Track
                r'\(Custom\)',                           # (Custom)
                r'_Custom'                               # _Custom
            ]
            
            # Apply all Custom_Backing_Track removal patterns
            for pattern in patterns_to_remove:
                if re.search(pattern, new_name):
                    new_name = re.sub(pattern, '', new_name)
                    logging.debug(f"Removed pattern '{pattern}' from filename")
            
            # STEP 2: Remove ALL existing track identifiers (parenthetical content)
            # This prevents accumulation of multiple track names like (Drum_Kit)(Bass)(Guitar)
            # Pattern explanation: \([^)]*\) matches any content within parentheses
            track_identifier_pattern = r'\([^)]*\)'
            
            # Find all existing track identifiers for logging
            existing_identifiers = re.findall(track_identifier_pattern, new_name)
            if existing_identifiers:
                logging.debug(f"Removing existing track identifiers: {existing_identifiers}")
                # Remove all parenthetical content (existing track identifiers)
                new_name = re.sub(track_identifier_pattern, '', new_name)
            
            # STEP 3: Create simplified filename with just track name (if provided)
            if track_name:
                # Clean track name for filename
                clean_track_name = track_name.replace('_', ' ').strip()
                
                # Get file extension from original file
                name_parts = new_name.rsplit('.', 1)
                if len(name_parts) == 2:
                    file_extension = name_parts[1]
                else:
                    file_extension = 'mp3'  # Default extension
                
                # Create simple filename with just track name
                new_name = f"{clean_track_name}.{file_extension}"
                
                logging.debug(f"Simplified filename to: {new_name}")
            
            # Clean up any double spaces or extra characters from the processing
            new_name = re.sub(r'\s+', ' ', new_name)  # Replace multiple spaces with single space
            new_name = new_name.replace(' .', '.')    # Fix spacing before file extension
            
            # Only rename if the name actually changed
            if new_name != original_name:
                new_path = file_path.parent / new_name
                
                # Avoid overwriting existing files
                if new_path.exists():
                    logging.warning(f"Target filename already exists, skipping cleanup: {new_name}")
                    return file_path
                
                # Rename the file
                file_path.rename(new_path)
                logging.info(f"📝 Cleaned filename: '{original_name}' → '{new_name}'")
                return new_path
            else:
                logging.debug(f"No cleanup needed for: {original_name}")
                return file_path
                
        except Exception as e:
            logging.warning(f"Could not clean filename for {file_path.name}: {e}")
            return file_path

    def validate_audio_content(self, file_path, track_name, expected_properties=None):
        """Report size and header oddities of a downloaded file as warnings.

        Advisory only: it cannot tell one track from another, and its result
        never decides success. The browser path decides with the site label
        (classify_download) and is_usable_track.

        Args:
            file_path (Path): Path to the downloaded audio file
            track_name (str): Expected track name for validation
            expected_properties (dict): Optional expected file properties
            
        Returns:
            dict: Validation results with status and details
        """
        validation_result = {
            'is_valid': True,
            'warnings': [],
            'errors': [],
            'file_info': {}
        }
        
        try:
            if not file_path.exists():
                validation_result['is_valid'] = False
                validation_result['errors'].append(f"File does not exist: {file_path}")
                return validation_result
            
            # Basic file validation
            file_size = file_path.stat().st_size
            file_ext = file_path.suffix.lower()
            
            validation_result['file_info'] = {
                'size_bytes': file_size,
                'size_mb': round(file_size / (1024 * 1024), 2),
                'extension': file_ext,
                'name': file_path.name
            }
            
            # File size validation (typical karaoke tracks are 3-15 MB)
            if file_size < 1024 * 1024:  # Less than 1 MB
                validation_result['warnings'].append(
                    f"File size is unusually small ({validation_result['file_info']['size_mb']} MB) - "
                    "may be incomplete or corrupted"
                )
            elif file_size > 50 * 1024 * 1024:  # More than 50 MB
                validation_result['warnings'].append(
                    f"File size is unusually large ({validation_result['file_info']['size_mb']} MB) - "
                    "may contain full song or multiple tracks"
                )
            
            # File format validation
            valid_extensions = ['.mp3', '.aif', '.wav', '.m4a']
            if file_ext not in valid_extensions:
                validation_result['warnings'].append(
                    f"Unexpected file format: {file_ext}. Expected: {valid_extensions}"
                )
            
            # Check if file appears to be audio (basic magic number check for MP3)
            try:
                with open(file_path, 'rb') as f:
                    header = f.read(4)
                    if file_ext == '.mp3':
                        # Check for MP3 magic numbers
                        if not (header.startswith(b'ID3') or header.startswith(b'\xff\xfb') or header.startswith(b'\xff\xf3')):
                            validation_result['warnings'].append(
                                "File may not be a valid MP3 audio file (unexpected header)"
                            )
            except Exception as e:
                validation_result['warnings'].append(f"Could not validate file header: {e}")
            
            # Track name correlation check
            filename_lower = file_path.name.lower()
            track_lower = track_name.lower()
            
            # Extract significant words from track name
            track_words = set(track_lower.replace('_', ' ').replace('-', ' ').split())
            skip_words = {'the', 'a', 'an', 'and', 'or', 'of', 'in', 'on', 'at', 'to', 'for', 'custom', 'backing', 'track'}
            significant_track_words = {word for word in track_words if word not in skip_words and len(word) > 2}
            
            if significant_track_words:
                # Check how many track words appear in filename
                matches = sum(1 for word in significant_track_words if word in filename_lower)
                match_ratio = matches / len(significant_track_words)
                
                if match_ratio < FILE_MATCH_MIN_RATIO:  # Less than 30% of words match
                    validation_result['warnings'].append(
                        f"Filename may not match track name - only {matches}/{len(significant_track_words)} "
                        f"significant words found in filename"
                    )
                elif match_ratio >= FILE_MATCH_HIGH_RATIO:  # 70% or more words match
                    validation_result['file_info']['name_correlation'] = 'good'
                else:
                    validation_result['file_info']['name_correlation'] = 'partial'
            
            # Additional validation based on expected properties
            if expected_properties:
                if 'expected_size_range' in expected_properties:
                    min_size, max_size = expected_properties['expected_size_range']
                    if not (min_size <= file_size <= max_size):
                        validation_result['warnings'].append(
                            f"File size ({validation_result['file_info']['size_mb']} MB) outside expected range "
                            f"({min_size/(1024*1024):.1f}-{max_size/(1024*1024):.1f} MB)"
                        )
            
            # Log validation results
            if validation_result['errors']:
                logging.error(f"❌ Content validation failed for {track_name}: {validation_result['errors']}")
            elif validation_result['warnings']:
                logging.warning(f"⚠️ Content validation warnings for {track_name}: {validation_result['warnings']}")
            else:
                logging.info(f"✅ Content validation passed for {track_name} ({validation_result['file_info']['size_mb']} MB)")
            
            return validation_result
            
        except Exception as e:
            validation_result['is_valid'] = False
            validation_result['errors'].append(f"Validation error: {str(e)}")
            logging.error(f"❌ Error during content validation for {track_name}: {e}")
            return validation_result
