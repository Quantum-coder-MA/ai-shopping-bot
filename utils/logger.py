"""
utils/logger.py
───────────────
Configures a shared logger used by all modules.
Log level is controlled via the LOG_LEVEL environment variable.
"""

import logging
import sys
from utils.config import config


def get_logger(name: str) -> logging.Logger:
    """
    Returns a named logger with a consistent format.

    Usage:
        from utils.logger import get_logger
        logger = get_logger(__name__)
    """
    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    return logger
