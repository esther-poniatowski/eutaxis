"""Verify that a filesystem observation retained the same file state."""

import os
from pathlib import Path

from .exceptions import CommandError


def require_stable_stat(initial: os.stat_result, final: os.stat_result, path: Path) -> None:
    """Reject identity, kind, mode, size, or write-time changes during a read."""
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(initial, field) != getattr(final, field) for field in fields):
        raise CommandError(f"Skill target changed during observation: {path}.")
