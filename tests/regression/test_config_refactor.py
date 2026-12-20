#!/usr/bin/env python3
"""
Test Configuration Refactor
Verify the new ConfigurationManager works correctly
"""

import sys
from pathlib import Path

import pytest

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from packages.configuration import ConfigurationManager


@pytest.mark.live
def test_configuration_refactor():
    """Test the refactored configuration system"""

    print("🔧 TESTING CONFIGURATION REFACTOR")
    print("=" * 50)

    # Test 1: Direct ConfigurationManager usage
    print("\n1. Testing ConfigurationManager class...")
    config_manager = ConfigurationManager("songs.yaml")

    songs = config_manager.load_songs_config()
    assert songs, "ConfigurationManager failed to load songs from songs.yaml"
    print(f"✅ ConfigurationManager loaded {len(songs)} songs")
    for song in songs:
        print(f"   - {song['name']}: key={song['key']:+d}")

    # Test 2: Integration with KaraokeVersionAutomator
    print("\n2. Testing integration with main automator...")
    automator = None
    try:
        from karaoke_automator import KaraokeVersionAutomator

        try:
            automator = KaraokeVersionAutomator(headless=True, show_progress=False)
        except Exception as e:
            # Browser-driven smoke test requires a working Chrome installation;
            # skip rather than fail when running in environments without it.
            import pytest
            pytest.skip(f"KaraokeVersionAutomator could not start Chrome: {e}")

        automator_songs = automator.load_songs_config()
        assert len(automator_songs) == len(songs), (
            f"Automator integration failed: automator loaded {len(automator_songs)} songs, "
            f"expected {len(songs)}"
        )
        print("✅ Automator integration working")

    finally:
        if automator is not None:
            try:
                automator.driver.quit()
            except Exception:
                pass

    print("\n🎉 ALL CONFIGURATION REFACTOR TESTS PASSED!")
    print("\n📊 REFACTOR BENEFITS:")
    print("✅ Clean separation of concerns")
    print("✅ Better error handling and logging")
    print("✅ Enhanced validation")
    print("✅ Type hints and documentation")


if __name__ == "__main__":
    print("=" * 50)
    try:
        test_configuration_refactor()
    except AssertionError as e:
        print(f"❌ CONFIGURATION REFACTOR FAILED: {e}")
        print("=" * 50)
        sys.exit(1)
    print("✅ CONFIGURATION REFACTOR SUCCESSFUL")
    print("=" * 50)