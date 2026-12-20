"""
Common click handling utilities with JavaScript fallback for Selenium WebDriver.

This module provides standardized click handling patterns to reduce code duplication
across the track management and download management modules.
"""

import logging

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement


def safe_click(driver: WebDriver, element: WebElement, element_description: str = "element") -> bool:
    """
    Safely click an element with JavaScript fallback if regular click is intercepted.
    
    Args:
        driver: Selenium WebDriver instance
        element: WebElement to click
        element_description: Description of element for logging (e.g., "download button", "solo button")
    
    Returns:
        bool: True if click succeeded, False otherwise
        
    Raises:
        Exception: Re-raises non-click-interception exceptions
    """
    try:
        # Try regular click first
        element.click()
        logging.debug(f"✅ {element_description} clicked successfully")
        return True
        
    except Exception as e:
        if "element click intercepted" in str(e):
            # Use JavaScript click as fallback
            logging.info(f"Click intercepted on {element_description}, using JavaScript click")
            try:
                driver.execute_script("arguments[0].click();", element)
                logging.debug(f"✅ {element_description} clicked via JavaScript")
                return True
            except Exception as js_error:
                logging.error(f"JavaScript click also failed on {element_description}: {js_error}")
                return False
        else:
            # Re-raise non-interception exceptions
            raise e


def js_click_with_scroll(driver: WebDriver, element: WebElement, element_description: str = "element") -> bool:
    """Scroll into view then click via JavaScript, skipping the native click attempt.

    Use this when empirical evidence shows the native click is always intercepted
    (e.g. the karaoke-version download button), so the exception round-trip from
    safe_click is pure overhead.
    """
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        driver.execute_script("arguments[0].click();", element)
        logging.debug(f"✅ {element_description} clicked via JavaScript (direct)")
        return True
    except Exception as e:
        logging.error(f"JS click failed on {element_description}: {e}")
        return False