"""Write the outcome of ``eutaxis declarations check`` as a log of the findings profile of Elenchos.

The writer of the package ``elenchos_profile`` builds the log, and this module adapts the defects
of the check, which are exceptions, into the findings of that writer. The log holds one run of the
driver ``eutaxis``, whose driver lists every rule of the catalogue of
``eutaxis.declarations.findings``. Each result names its rule, its message and one location. The
resource ``path:<file>`` names the file concerned, relative to ``SRCROOT``, with the line and the
column of the closest node that the file holds, when they are known. The locus is the JSON Pointer
of the node, built from the key path that the error carries. An error that carries no key path
concerns the whole file, and its locus is empty. A defect that names no file, such as a defect of
the acquisition contract, concerns the manifest of the check. A path that the profile cannot name,
absolute or outside the workspace, falls back to the root of the workspace, ``./``.

The check stops at its first defect, so a run that reports a defect stopped before its end: its
outcome is incomplete, with one reason per cause of the stop. An operational failure, such as an
unreadable source, is no defect of the corpus, and appears as such a reason only. The analysis
begins with the command, so the outcome always declares the analysis begun. The gate builds the
identity of each result and writes its suppressions; a producer writes neither.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import elenchos_profile as profile

from .. import __version__
from .findings import RULES, TOOL_NAME, rule_of

WORKSPACE_ROOT = "./"
"""The resource of a path that the profile cannot name."""

TOOL = profile.Tool(
    TOOL_NAME,
    __version__,
    [profile.Rule(rule.id, rule.description, rule.level) for rule in RULES],
)
""":meta hide-value:

The driver of the log, which lists every rule of the catalogue."""


def resource_path(path: object) -> str:
    """Return the workspace-relative POSIX path of ``path``, or ``./`` when it has none.

    A path has none when it is absolute, empty, or holds a ``..`` segment.

    Examples
    --------
    >>> resource_path("declarations/rule.yaml")
    'declarations/rule.yaml'
    >>> resource_path("/elsewhere/rule.yaml")
    './'
    """
    posix = PurePosixPath(Path(str(path)).as_posix())
    if posix.is_absolute() or not posix.parts or ".." in posix.parts:
        return WORKSPACE_ROOT
    return posix.as_posix()


def declaration_check_log(
    defects: Sequence[BaseException] = (),
    *,
    manifest: str,
    stopped: Sequence[str] = (),
) -> dict[str, Any]:
    """Return the log of one run of ``eutaxis declarations check``.

    Parameters
    ----------
    defects : Sequence[BaseException]
        The defects of the corpus detected by the run, each of a class of the catalogue.
    manifest : str
        The workspace-relative path of the acquisition manifest of the check, the resource of a
        defect that names no file.
    stopped : Sequence[str]
        Why the analysis stopped before its end, one reason per notification; empty for a
        complete run.

    Returns
    -------
    dict[str, Any]
        The log, in the canonical form of the findings profile; ``elenchos_profile.log_text``
        returns its text.
    """
    outcome: profile.Complete | profile.Incomplete = (
        profile.Incomplete(list(stopped)) if stopped else profile.Complete()
    )
    findings = [_finding(defect, manifest) for defect in defects]
    return profile.build_log(TOOL, findings, outcome)


def _finding(defect: BaseException, manifest: str) -> profile.Finding:
    """Adapt one defect into a finding at its file, its locus and its region.

    A finding at the root of the workspace names no node of a file, so it carries neither a
    locus nor a region.
    """
    rule = rule_of(defect)
    source = getattr(defect, "path", None)
    path = resource_path(manifest if source is None else source)
    if path == WORKSPACE_ROOT:
        return profile.Finding(rule.id, str(defect) or rule.description, "path:" + path)
    keys = getattr(defect, "document_path", None) or ()
    return profile.Finding(
        rule.id,
        str(defect) or rule.description,
        "path:" + path,
        locus=profile.pointer(keys),
        region=_region(defect),
    )


def _region(defect: BaseException) -> profile.Region | None:
    """Return the one-based line, and the column when known, that ``defect`` carries."""
    line = _position(getattr(defect, "line", None))
    if line is None:
        return None
    return profile.Region(line, _position(getattr(defect, "column", None)))


def _position(value: object) -> int | None:
    """Return ``value`` when it is a positive integer, otherwise ``None``."""
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None
