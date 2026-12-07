"""Write the outcome of ``eutaxis declarations check`` as a log of the findings profile of Elenchos.

The log holds one run of the driver ``eutaxis``, whose driver lists every rule of the catalogue
of ``eutaxis.declarations.findings``. Each result names its rule, its level and its message, and
one location. The physical location names the file concerned, relative to ``SRCROOT``, with the
line and the column of the closest node that the file holds, when they are known. The logical
location ``path:<file>#<locus>`` names the same file, and the locus is the JSON Pointer of the
node, built from the key path that the error carries. An error that carries no key path concerns
the whole file, and its locus is empty. A defect that names no file, such as a defect of the
acquisition contract, concerns the manifest of the check. A path that the profile cannot name,
absolute or outside the workspace, falls back to the root of the workspace, ``./``.

The run holds one invocation, which states whether the analysis ran to its end. The check stops
at its first defect, so a run that reports a defect stopped before its end: its invocation fails,
with one notification of level ``error`` per reason why it stopped. An operational failure, such
as an unreadable source, is no defect of the corpus, and appears as such a notification only. The
analysis begins with the command, so ``results`` is always written. The gate builds the identity
of each result and writes its suppressions; a producer writes neither.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from .. import __version__
from .findings import RULES, TOOL_NAME, rule_of

SARIF_VERSION = "2.1.0"
SARIF_SCHEMA = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/"
    "sarif-schema-2.1.0.json"
)
"""Schema URI of SARIF 2.1.0, errata 01."""
URI_BASE_ID = "SRCROOT"
COLUMN_KIND = "unicodeCodePoints"
"""PyYAML counts the columns of a source position in code points."""
WORKSPACE_ROOT = "./"
"""The resource of a path that the profile cannot name."""

# The characters of an RFC 3986 path segment kept as written, besides unreserved characters: the
# sub-delimiters and ``@``. A colon is encoded, so that a first segment never reads as a scheme.
_URI_SAFE = "/!$&'()*+,;=@"


def pointer(keys: Sequence[str | int]) -> str:
    """Return the JSON Pointer of a key path, escaping ``~`` and ``/`` in each key."""
    return "".join("/" + str(key).replace("~", "~0").replace("/", "~1") for key in keys)


def resource_path(path: object) -> str:
    """Return the workspace-relative POSIX path of ``path``, or ``./`` when it has none.

    A path has none when it is absolute, empty, or holds a ``..`` segment.
    """
    posix = PurePosixPath(Path(str(path)).as_posix())
    if posix.is_absolute() or not posix.parts or ".." in posix.parts:
        return WORKSPACE_ROOT
    return posix.as_posix()


def declaration_check_sarif(
    defects: Sequence[BaseException] = (),
    *,
    manifest: str,
    stopped: Sequence[str] = (),
) -> bytes:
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
    bytes
        The log as canonical JSON, ended by one line feed.
    """
    rules = [
        {
            "id": rule.id,
            "shortDescription": {"text": rule.description},
            "defaultConfiguration": {"level": rule.level},
        }
        for rule in RULES
    ]
    run = {
        "tool": {"driver": {"name": TOOL_NAME, "version": __version__, "rules": rules}},
        "invocations": [_invocation(stopped)],
        "columnKind": COLUMN_KIND,
        "results": [_result(defect, manifest) for defect in defects],
    }
    document = {"$schema": SARIF_SCHEMA, "version": SARIF_VERSION, "runs": [run]}
    return (
        json.dumps(
            document,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )


def _invocation(stopped: Sequence[str]) -> dict[str, object]:
    """Return the invocation of a run, failed with each reason of ``stopped``."""
    if not stopped:
        return {"executionSuccessful": True}
    return {
        "executionSuccessful": False,
        "toolExecutionNotifications": [
            {"level": "error", "message": {"text": reason}} for reason in stopped
        ],
    }


def _result(defect: BaseException, manifest: str) -> dict[str, object]:
    """Write one defect as a result of the profile."""
    rule = rule_of(defect)
    return {
        "ruleId": rule.id,
        "level": rule.level,
        "message": {"text": str(defect) or rule.description},
        "locations": [_location(defect, manifest)],
    }


def _location(defect: BaseException, manifest: str) -> dict[str, object]:
    """Return the physical and the logical location of ``defect``."""
    source = getattr(defect, "path", None)
    path = resource_path(manifest if source is None else source)
    keys = getattr(defect, "document_path", None) or ()
    locus = pointer(keys) if path != WORKSPACE_ROOT else ""
    resource = "path:" + path.replace("%", "%25").replace("#", "%23")
    physical: dict[str, object] = {
        "artifactLocation": {
            "uri": quote(path, safe=_URI_SAFE),
            "uriBaseId": URI_BASE_ID,
        }
    }
    region = _region(defect)
    if region and path != WORKSPACE_ROOT:
        physical["region"] = region
    return {
        "physicalLocation": physical,
        "logicalLocations": [{"name": f"{resource}#{locus}" if locus else resource}],
    }


def _region(defect: BaseException) -> dict[str, int]:
    """Return the one-based line, and the column when known, that ``defect`` carries."""
    line = _position(getattr(defect, "line", None))
    if line is None:
        return {}
    region = {"startLine": line}
    column = _position(getattr(defect, "column", None))
    if column is not None:
        region["startColumn"] = column
    return region


def _position(value: object) -> int | None:
    """Return ``value`` when it is a positive integer, otherwise ``None``."""
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None
