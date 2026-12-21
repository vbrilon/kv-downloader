#!/usr/bin/env python3
"""
Unit Tests for Click Handlers

Tests click handling utilities.
"""

import logging
import sys
from pathlib import Path
from unittest import TestCase

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))




class TestClickHandlersConfiguration(TestCase):
    """Test click handlers use correct configuration values"""
    
    def test_configuration_import_accessibility(self):
        """Test that required configuration constants are accessible"""
        # This ensures configuration imports don't break
        from packages.configuration.config import WEBDRIVER_BRIEF_TIMEOUT

        # Verify they are numeric values
        self.assertTrue(isinstance(WEBDRIVER_BRIEF_TIMEOUT, (int, float)))
        
        # Verify reasonable timeout values
        self.assertGreater(WEBDRIVER_BRIEF_TIMEOUT, 0)
        self.assertLess(WEBDRIVER_BRIEF_TIMEOUT, 10)  # Should be brief


def test_js_click_with_scroll_skips_native_click(mocker):
    """js_click_with_scroll must not call element.click(), only execute_script."""
    from packages.utils.click_handlers import js_click_with_scroll
    driver = mocker.Mock()
    element = mocker.Mock()

    js_click_with_scroll(driver, element, "download button")

    element.click.assert_not_called()
    driver.execute_script.assert_any_call("arguments[0].click();", element)


if __name__ == "__main__":
    # Setup basic logging for tests
    logging.basicConfig(level=logging.WARNING)

    import unittest
    unittest.main()