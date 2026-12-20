#!/usr/bin/env python3
"""
Unit Tests for Authentication System

Tests the LoginManager class including login flows, session persistence,
logout fallbacks, form field discovery, and cookie management to prevent
regressions in the critical authentication system.
"""

import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, call, patch

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By

from packages.authentication.login_manager import LoginManager


class TestLoginManagerInitialization(TestCase):
    """Test LoginManager initialization and setup"""
    
    def setUp(self):
        """Set up mock driver and wait objects"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
    
    def test_initialization(self):
        """Test LoginManager stores its driver and wait"""
        manager = LoginManager(self.mock_driver, self.mock_wait)

        self.assertEqual(manager.driver, self.mock_driver)
        self.assertEqual(manager.wait, self.mock_wait)


class TestLoginStatusChecking(TestCase):
    """Test login status detection methods"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    def test_is_logged_in_finds_my_account(self):
        """Test login detection via 'My Account' element"""
        # Mock finding 'My Account' element
        mock_element = Mock()
        self.mock_driver.find_elements.return_value = [mock_element]
        
        result = self.manager.is_logged_in()
        
        self.assertTrue(result)
        self.mock_driver.find_elements.assert_called_with(
            By.XPATH, "//*[contains(text(), 'My Account')]"
        )
    
    def test_is_logged_in_no_login_links_fallback(self):
        """Test login detection via absence of login links"""
        # Mock no 'My Account' but also no login links
        self.mock_driver.find_elements.side_effect = [
            [],  # No 'My Account' elements
            []   # No login links
        ]
        
        result = self.manager.is_logged_in()
        
        self.assertTrue(result)
        
        # Verify both checks were made
        expected_calls = [
            call(By.XPATH, "//*[contains(text(), 'My Account')]"),
            call(By.XPATH, "//a[contains(text(), 'Log in')]")
        ]
        self.mock_driver.find_elements.assert_has_calls(expected_calls)
    
    def test_is_logged_in_login_links_present(self):
        """Test login detection when login links are present (not logged in)"""
        # Mock no 'My Account' but login links present
        mock_login_link = Mock()
        self.mock_driver.find_elements.side_effect = [
            [],  # No 'My Account' elements
            [mock_login_link]  # Login links present
        ]
        
        result = self.manager.is_logged_in()
        
        self.assertFalse(result)
    
    @patch('packages.authentication.login_manager.logging.info')
    def test_is_logged_in_logging_behavior(self, mock_log):
        """Test is_logged_in logs appropriate messages"""
        # Test logged in scenario
        mock_element = Mock()
        self.mock_driver.find_elements.return_value = [mock_element]
        
        self.manager.is_logged_in()
        
        mock_log.assert_called_with("✅ User is logged in: Found 'My Account' in header")


class TestLogoutFunctionality(TestCase):
    """Test logout methods and fallback strategies"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    @patch.object(LoginManager, '_attempt_direct_logout')
    @patch.object(LoginManager, '_fallback_cookie_logout')
    def test_logout_direct_success(self, mock_cookie_logout, mock_direct_logout):
        """Test logout succeeds with direct logout"""
        mock_direct_logout.return_value = True
        
        result = self.manager.logout()
        
        self.assertTrue(result)
        mock_direct_logout.assert_called_once()
        mock_cookie_logout.assert_not_called()
    
    @patch.object(LoginManager, '_attempt_direct_logout')
    @patch.object(LoginManager, '_fallback_cookie_logout')
    def test_logout_fallback_to_cookies(self, mock_cookie_logout, mock_direct_logout):
        """Test logout falls back to cookie logout when direct fails"""
        mock_direct_logout.return_value = False
        mock_cookie_logout.return_value = True
        
        result = self.manager.logout()
        
        self.assertTrue(result)
        mock_direct_logout.assert_called_once()
        mock_cookie_logout.assert_called_once()
    
    def test_attempt_direct_logout_finds_logout_link(self):
        """Test direct logout finds and clicks logout link"""
        mock_element = Mock()
        mock_element.is_displayed.return_value = True
        mock_element.text = "Log out"
        
        self.mock_driver.find_element.return_value = mock_element
        
        with patch.object(self.manager, '_direct_logout_click', return_value=True):
            result = self.manager._attempt_direct_logout()
            
            self.assertTrue(result)
    
    def test_attempt_direct_logout_handles_my_account_menu(self):
        """Test direct logout handles 'My Account' menu navigation"""
        mock_element = Mock()
        mock_element.is_displayed.return_value = True
        mock_element.text = "My Account"
        
        self.mock_driver.find_element.return_value = mock_element
        
        with patch.object(self.manager, '_logout_via_account_menu', return_value=True) as mock_account_menu:
            result = self.manager._attempt_direct_logout()
            
            self.assertTrue(result)
            mock_account_menu.assert_called_once_with(mock_element)
    
    def test_attempt_direct_logout_no_elements_found(self):
        """Test direct logout when no logout elements are found"""
        self.mock_driver.find_element.side_effect = NoSuchElementException("Not found")

        result = self.manager._attempt_direct_logout()

        # Loop exhausts every selector and returns False after all fail
        self.assertFalse(result)
        self.assertEqual(self.mock_driver.find_element.call_count, 4)


class TestFormFieldDiscovery(TestCase):
    """Test form field discovery and filling logic"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    def test_find_username_field_by_name(self):
        """Test finding username field by name attribute"""
        mock_field = Mock()
        self.mock_wait.until.return_value = mock_field
        
        result = self.manager._find_username_field()
        
        self.assertEqual(result, mock_field)
        self.mock_wait.until.assert_called_once()
    
    def test_find_password_field_by_name(self):
        """Test finding password field by name attribute"""
        mock_field = Mock()
        mock_field.is_displayed.return_value = True
        self.mock_driver.find_element.return_value = mock_field

        result = self.manager._find_password_field()

        self.assertEqual(result, mock_field)
        # First selector (By.NAME, "frm_password") should match immediately
        self.mock_driver.find_element.assert_called_once()
    
    def test_find_submit_button_multiple_selectors(self):
        """Test finding submit button tries multiple selectors"""
        mock_button = Mock()
        
        # Mock first selector fails, second succeeds
        self.mock_driver.find_element.side_effect = [
            NoSuchElementException("First not found"),
            mock_button
        ]
        
        result = self.manager._find_submit_button()
        
        self.assertEqual(result, mock_button)
        self.assertEqual(self.mock_driver.find_element.call_count, 2)
    
    def test_find_submit_button_no_button_found(self):
        """Test submit button search when no button exists"""
        self.mock_driver.find_element.side_effect = NoSuchElementException("Not found")
        
        result = self.manager._find_submit_button()
        
        self.assertIsNone(result)
    
    def test_fill_credentials(self):
        """Test filling username and password fields"""
        mock_username_field = Mock()
        mock_password_field = Mock()
        
        self.manager._fill_credentials(
            mock_username_field, "test_user",
            mock_password_field, "test_pass"
        )
        
        # Verify fields are cleared and filled
        mock_username_field.clear.assert_called_once()
        mock_username_field.send_keys.assert_called_once_with("test_user")
        mock_password_field.clear.assert_called_once()
        mock_password_field.send_keys.assert_called_once_with("test_pass")


class TestLoginFlow(TestCase):
    """Test complete login workflow"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    @patch.object(LoginManager, 'is_logged_in')
    @patch.object(LoginManager, 'click_login_link')
    def test_login_already_logged_in(self, mock_click_link, mock_is_logged_in):
        """Test login short-circuits when already logged in"""
        mock_is_logged_in.return_value = True

        result = self.manager.login("user", "pass")

        self.assertTrue(result)
        mock_click_link.assert_not_called()
    
    @patch.object(LoginManager, 'is_logged_in')
    @patch.object(LoginManager, 'click_login_link')
    @patch.object(LoginManager, 'fill_login_form')
    def test_login_success_flow(self, mock_fill_form, mock_click_link, mock_is_logged_in):
        """Test successful login flow"""
        # Not logged in initially, then logged in after form submission
        mock_is_logged_in.side_effect = [False, True]
        mock_click_link.return_value = True
        mock_fill_form.return_value = True
        
        result = self.manager.login("user", "pass")

        self.assertTrue(result)
        mock_click_link.assert_called_once()
        mock_fill_form.assert_called_once_with("user", "pass")
    
    @patch.object(LoginManager, 'is_logged_in')
    @patch.object(LoginManager, 'click_login_link')
    def test_login_click_link_failure(self, mock_click_link, mock_is_logged_in):
        """Test login failure when clicking login link fails"""
        mock_is_logged_in.return_value = False
        mock_click_link.return_value = False
        
        result = self.manager.login("user", "pass")
        
        self.assertFalse(result)
    
    @patch.object(LoginManager, 'is_logged_in')
    def test_login_force_relogin(self, mock_is_logged_in):
        """Test force relogin ignores existing session"""
        mock_is_logged_in.return_value = True

        with patch.object(self.manager, 'click_login_link', return_value=True):
            with patch.object(self.manager, 'fill_login_form', return_value=True):
                result = self.manager.login("user", "pass", force_relogin=True)

                self.assertTrue(result)


class TestCookieManagement(TestCase):
    """Test cookie-based logout and management"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    def test_fallback_cookie_logout(self):
        """Test fallback cookie logout clears cookies and refreshes the page"""
        result = self.manager._fallback_cookie_logout()

        self.assertTrue(result)
        self.mock_driver.delete_all_cookies.assert_called_once()
        self.mock_driver.refresh.assert_called_once()
    
class TestLoginFormInteraction(TestCase):
    """Test login form interaction and submission"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)
    
    @patch('packages.authentication.login_manager.logging.info')
    def test_click_login_link_success(self, mock_log):
        """Test successful login link clicking"""
        mock_element = Mock()
        mock_element.text = "Log in"
        mock_element.is_displayed.return_value = True
        self.mock_driver.find_element.return_value = mock_element
        
        result = self.manager.click_login_link()
        
        self.assertTrue(result)
        mock_element.click.assert_called_once()
        # Check that log message contains the element text
        mock_log.assert_called_with("Clicking login link: 'Log in'")
    
    def test_click_login_link_not_found(self):
        """Test login link clicking when element not found"""
        self.mock_driver.find_element.side_effect = NoSuchElementException("Not found")
        
        result = self.manager.click_login_link()
        
        self.assertFalse(result)
    
    def test_fill_login_form_success(self):
        """Test successful login form filling"""
        mock_username_field = Mock()
        mock_password_field = Mock()
        mock_submit_button = Mock()
        
        with patch.object(self.manager, '_find_username_field', return_value=mock_username_field):
            with patch.object(self.manager, '_find_password_field', return_value=mock_password_field):
                with patch.object(self.manager, '_find_submit_button', return_value=mock_submit_button):
                    with patch.object(self.manager, '_submit_form', return_value=True):
                        result = self.manager.fill_login_form("user", "pass")
                        
                        self.assertTrue(result)
    
    def test_fill_login_form_missing_username_field(self):
        """Test login form filling when username field is missing"""
        with patch.object(self.manager, '_find_username_field', return_value=None):
            result = self.manager.fill_login_form("user", "pass")
            
            self.assertFalse(result)
    
    def test_fill_login_form_missing_password_field(self):
        """Test login form filling when password field is missing"""
        mock_username_field = Mock()
        
        with patch.object(self.manager, '_find_username_field', return_value=mock_username_field):
            with patch.object(self.manager, '_find_password_field', return_value=None):
                result = self.manager.fill_login_form("user", "pass")
                
                self.assertFalse(result)


class TestAuthenticationIntegration(TestCase):
    """Integration tests for authentication system"""
    
    def setUp(self):
        """Set up LoginManager with mock dependencies"""
        self.mock_driver = Mock()
        self.mock_wait = Mock()
        self.manager = LoginManager(self.mock_driver, self.mock_wait)

    def test_complete_login_logout_cycle(self):
        """Test complete login followed by logout"""
        # Mock successful login
        with patch.object(self.manager, 'is_logged_in', side_effect=[False, True, False]):
            with patch.object(self.manager, 'click_login_link', return_value=True):
                with patch.object(self.manager, 'fill_login_form', return_value=True):
                    # Login
                    login_result = self.manager.login("user", "pass")
                    self.assertTrue(login_result)

                    # Logout
                    with patch.object(self.manager, '_attempt_direct_logout', return_value=True):
                        logout_result = self.manager.logout()
                        self.assertTrue(logout_result)


if __name__ == "__main__":
    import unittest
    unittest.main()