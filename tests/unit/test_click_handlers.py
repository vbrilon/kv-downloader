#!/usr/bin/env python3
"""
Unit Tests for Click Handlers

Tests click handling utilities.
"""

import logging
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from selenium.common.exceptions import (
    WebDriverException,
)

from packages.utils.click_handlers import safe_click


class TestSafeClick(TestCase):
    """Test safe_click function behavior"""
    
    def setUp(self):
        """Set up mock objects for tests"""
        self.mock_driver = Mock()
        self.mock_element = Mock()
        self.mock_element.click = Mock()
        
    @patch('packages.utils.click_handlers.logging.debug')
    def test_safe_click_success(self, mock_log_debug):
        """Test successful regular click"""
        # Setup
        self.mock_element.click.return_value = None
        
        # Execute
        result = safe_click(self.mock_driver, self.mock_element, "test button")
        
        # Verify
        self.assertTrue(result)
        self.mock_element.click.assert_called_once()
        mock_log_debug.assert_called_once_with("✅ test button clicked successfully")
    
    @patch('packages.utils.click_handlers.logging.error')
    @patch('packages.utils.click_handlers.logging.debug')
    @patch('packages.utils.click_handlers.logging.info')
    def test_safe_click_intercepted_javascript_success(self, mock_log_info, mock_log_debug, mock_log_error):
        """Test click interception with successful JavaScript fallback"""
        # Setup - Use Exception with intercepted text (how the actual code detects interception)
        self.mock_element.click.side_effect = Exception("element click intercepted: some details")
        self.mock_driver.execute_script.return_value = None
        
        # Execute
        result = safe_click(self.mock_driver, self.mock_element, "intercepted button")
        
        # Verify
        self.assertTrue(result)
        self.mock_element.click.assert_called_once()
        self.mock_driver.execute_script.assert_called_once_with("arguments[0].click();", self.mock_element)
        
        # Check logging
        mock_log_info.assert_called_once_with("Click intercepted on intercepted button, using JavaScript click")
        mock_log_debug.assert_called_once_with("✅ intercepted button clicked via JavaScript")
        mock_log_error.assert_not_called()
    
    @patch('packages.utils.click_handlers.logging.error')
    @patch('packages.utils.click_handlers.logging.info')
    def test_safe_click_intercepted_javascript_failure(self, mock_log_info, mock_log_error):
        """Test click interception with JavaScript fallback failure"""
        # Setup
        self.mock_element.click.side_effect = Exception("element click intercepted: some details")
        self.mock_driver.execute_script.side_effect = WebDriverException("JS execution failed")
        
        # Execute
        result = safe_click(self.mock_driver, self.mock_element, "failed button")
        
        # Verify
        self.assertFalse(result)
        self.mock_element.click.assert_called_once()
        self.mock_driver.execute_script.assert_called_once()
        
        # Check logging
        mock_log_info.assert_called_once_with("Click intercepted on failed button, using JavaScript click")
        # Check that error message contains the WebDriverException details (may have Message: prefix)
        mock_log_error.assert_called_once()
        error_call_args = mock_log_error.call_args[0][0]
        self.assertIn("JavaScript click also failed on failed button:", error_call_args)
        self.assertIn("JS execution failed", error_call_args)
    
    @patch('packages.utils.click_handlers.logging.error')
    @patch('packages.utils.click_handlers.logging.info')
    def test_safe_click_intercepted_generic_exception_message(self, mock_log_info, mock_log_error):
        """Test click interception detection with generic exception containing intercepted text"""
        # Setup - Generic exception with "element click intercepted" in message
        generic_exception = Exception("element click intercepted: some details")
        self.mock_element.click.side_effect = generic_exception
        self.mock_driver.execute_script.return_value = None
        
        # Execute
        result = safe_click(self.mock_driver, self.mock_element, "generic intercepted")
        
        # Verify
        self.assertTrue(result)
        mock_log_info.assert_called_once_with("Click intercepted on generic intercepted, using JavaScript click")
    
    def test_safe_click_non_interception_exception_reraise(self):
        """Test non-interception exceptions are re-raised"""
        # Setup
        self.mock_element.click.side_effect = WebDriverException("Non-interception error")
        
        # Execute & Verify
        with self.assertRaises(WebDriverException) as context:
            safe_click(self.mock_driver, self.mock_element, "error button")
        
        # WebDriverException may have "Message: " prefix
        self.assertIn("Non-interception error", str(context.exception))
        self.mock_element.click.assert_called_once()
        self.mock_driver.execute_script.assert_not_called()
    
    @patch('packages.utils.click_handlers.logging.debug')
    def test_safe_click_default_element_description(self, mock_log_debug):
        """Test default element description when none provided"""
        # Setup
        self.mock_element.click.return_value = None
        
        # Execute
        result = safe_click(self.mock_driver, self.mock_element)
        
        # Verify
        self.assertTrue(result)
        mock_log_debug.assert_called_once_with("✅ element clicked successfully")
    
    def test_safe_click_preserves_driver_and_element_references(self):
        """Test function uses the exact driver and element objects passed"""
        # Setup
        specific_driver = Mock()
        specific_element = Mock()
        specific_element.click.return_value = None
        
        # Execute
        safe_click(specific_driver, specific_element)
        
        # Verify exact objects were used
        specific_element.click.assert_called_once()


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