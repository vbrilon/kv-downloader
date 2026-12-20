#!/usr/bin/env python3
"""
Unit tests for session persistence functionality
Tests the login_with_session_persistence workflow
"""

import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent.parent))

from packages.authentication.login_manager import LoginManager

TEST_CREDENTIALS = {"username": "test-user", "password": "test-pass"}


def test_session_workflow():
    """Test the complete session workflow logic"""
    print("\n🔄 TESTING COMPLETE SESSION WORKFLOW")
    print("="*60)

    # Create temporary session file
    with tempfile.NamedTemporaryFile(suffix='.pkl', delete=False) as temp_file:
        session_file = temp_file.name

    try:
        # Mock everything needed
        mock_driver = Mock()
        mock_wait = Mock()

        login_manager = LoginManager(mock_driver, mock_wait, session_file)

        # login_with_session_persistence first checks Chrome's native session via
        # is_logged_in(); only if that fails does it fall back to fresh login().
        login_manager.login = Mock(return_value=True)
        login_manager.is_logged_in = Mock(return_value=False)
        # save_session is invoked when native session is detected; stub it out so
        # the pickle path on the mocked driver is not exercised.
        login_manager.save_session = Mock(return_value=True)

        print("1️⃣ Testing first login (no native session, no saved session)...")
        # Explicit credentials: the defaults come from .env, which worktrees lack.
        result1 = login_manager.login_with_session_persistence(**TEST_CREDENTIALS)
        assert result1, "First login should succeed"
        login_manager.login.assert_called_once()
        # is_logged_in is consulted before falling back to fresh login.
        login_manager.is_logged_in.assert_called_once()
        print("✅ Fresh login performed correctly")

        print("\n2️⃣ Testing native Chrome session shortcut...")
        login_manager.login.reset_mock()
        login_manager.save_session.reset_mock()
        login_manager.is_logged_in = Mock(return_value=True)

        result2 = login_manager.login_with_session_persistence(**TEST_CREDENTIALS)
        assert result2, "Native session shortcut should succeed"
        login_manager.login.assert_not_called()
        login_manager.save_session.assert_called_once()
        print("✅ Native session shortcut skipped fresh login correctly")

        print("\n3️⃣ Testing force relogin...")
        login_manager.login.reset_mock()
        login_manager.save_session.reset_mock()
        login_manager.is_logged_in.reset_mock()

        result3 = login_manager.login_with_session_persistence(
            force_relogin=True, **TEST_CREDENTIALS
        )
        assert result3, "Force relogin should succeed"
        login_manager.login.assert_called_once()
        # Force relogin must bypass the native-session shortcut entirely.
        login_manager.is_logged_in.assert_not_called()
        print("✅ Force relogin performed fresh login correctly")

        print("\n🎉 ALL WORKFLOW TESTS PASSED!")

    finally:
        # Cleanup
        try:
            Path(session_file).unlink()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    print("🔐 SESSION PERSISTENCE TESTING")
    print("Testing the login_with_session_persistence workflow")
    print()

    try:
        test_session_workflow()
    except AssertionError as e:
        print("\n" + "="*60)
        print("❌ SOME TESTS FAILED!")
        print(f"⚠️  {e}")
        sys.exit(1)

    print("\n" + "="*60)
    print("🎉 ALL SESSION PERSISTENCE TESTS PASSED!")
    print("✅ Session persistence is working correctly")
    sys.exit(0)