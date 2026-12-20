"""Configuration management package for karaoke automation"""

from .config import (
    DOWNLOAD_FOLDER,
    PASSWORD,
    USERNAME,
)
from .config_manager import ConfigurationManager

__all__ = [
    'ConfigurationManager',
    # Core configuration constants (actively used)
    'USERNAME',
    'PASSWORD',
    'DOWNLOAD_FOLDER',
]
