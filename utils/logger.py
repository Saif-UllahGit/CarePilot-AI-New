"""Structured logging configuration for Sehat Saathi AI."""

from __future__ import annotations

import logging
import os
from pathlib import Path

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger instance for the given module name."""
    global _CONFIGURED
    logger = logging.getLogger(name)

    if not _CONFIGURED:
        level_name = os.getenv("LOG_LEVEL", "INFO").upper()
        level = getattr(logging, level_name, logging.INFO)

        root = logging.getLogger("sehat_saathi")
        root.setLevel(level)

        if not root.handlers:
            stream_handler = logging.StreamHandler()
            stream_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            root.addHandler(stream_handler)

            try:
                log_dir = Path("logs")
                log_dir.mkdir(parents=True, exist_ok=True)
                file_handler = logging.FileHandler(
                    log_dir / "sehat_saathi.log", encoding="utf-8"
                )
                file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
                root.addHandler(file_handler)
            except OSError:
                # Fall back to console logging if filesystem is read-only.
                pass

        _CONFIGURED = True

    if not name.startswith("sehat_saathi"):
        return logging.getLogger(f"sehat_saathi.{name}")
    return logger
