"""Utility functions package for karaoke automation"""

from .click_handlers import js_click_with_scroll, safe_click
from .error_handling import (
    ErrorContext,
    selenium_safe,
    validation_safe,
)
from .logging_setup import setup_logging
from .solo_state import ACTIVE_SOLO_CLASS_TOKENS, is_solo_button_active

__all__ = [
    'setup_logging',
    'safe_click',
    'js_click_with_scroll',
    'selenium_safe',
    'validation_safe',
    'ErrorContext',
    'ACTIVE_SOLO_CLASS_TOKENS',
    'is_solo_button_active'
]
