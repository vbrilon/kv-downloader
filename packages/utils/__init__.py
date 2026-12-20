"""Utility functions package for karaoke automation"""

from .baseline_tester import (
    BASELINE_CONFIGURATIONS,
    PerformanceBaselineTester,
    list_baselines,
    quick_regression_test,
    run_ab_test,
)
from .click_handlers import js_click_with_scroll, safe_click, safe_click_with_scroll
from .error_handling import (
    ErrorContext,
    file_operation_safe,
    retry_on_failure,
    selenium_safe,
    validation_safe,
)
from .logging_setup import setup_logging
from .performance_profiler import (
    PerformanceProfiler,
    get_profiler,
    initialize_profiler,
    profile_selenium,
    profile_timing,
)
from .solo_state import ACTIVE_SOLO_CLASS_TOKENS, is_solo_button_active

__all__ = [
    'setup_logging',
    'safe_click',
    'safe_click_with_scroll',
    'js_click_with_scroll',
    'selenium_safe',
    'validation_safe',
    'file_operation_safe',
    'retry_on_failure',
    'ErrorContext',
    'PerformanceProfiler',
    'get_profiler',
    'initialize_profiler',
    'profile_timing',
    'profile_selenium',
    'PerformanceBaselineTester',
    'BASELINE_CONFIGURATIONS',
    'run_ab_test',
    'list_baselines',
    'quick_regression_test',
    'ACTIVE_SOLO_CLASS_TOKENS',
    'is_solo_button_active'
]