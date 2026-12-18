"""Verify portable releases independently of consumer deployment policy."""

from .bundle import Release, read_file, read_release

__all__ = ["Release", "read_file", "read_release"]
