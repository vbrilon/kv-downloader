"""
Click helper for Selenium WebDriver: scroll into view, then click via JavaScript.
"""

import logging

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement


def js_click_with_scroll(driver: WebDriver, element: WebElement, element_description: str = "element") -> bool:
    """Scroll into view then click via JavaScript, skipping the native click attempt.

    The site's download button always intercepts a native click, so the
    native attempt is skipped.
    """
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        driver.execute_script("arguments[0].click();", element)
        logging.debug(f"✅ {element_description} clicked via JavaScript (direct)")
        return True
    except Exception as e:
        logging.error(f"JS click failed on {element_description}: {e}")
        return False