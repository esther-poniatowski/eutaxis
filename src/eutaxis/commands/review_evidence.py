"""Bind independent judgments to exact inputs without interpreting their merit."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Literal

from .exceptions import CommandError


def _text(value: object, field: str) -> str:
    """Reject missing or blank evidence, preserving the original text."""
    if not isinstance(value, str) or not value.strip():
        raise CommandError(f"Expected nonempty {field}.")
    return value


@dataclass(frozen=True)
class ReviewTarget:
    """The trusted inputs to one review, independent of host and domain."""

    author: str
    source: str
    task: str
    draft: str
    criteria: Mapping[str, str]

    def binding(self) -> dict[str, str]:
        """Identify every input by its exact UTF-8 bytes.

        >>> target = ReviewTarget("a", "source", "task", "draft", {"scope": "Check scope"})
        >>> target.binding()["author"]
        'a'
        """
        if not self.criteria:
            raise CommandError("Review requires at least one criterion.")
        criteria = {
            _text(key, "criterion identifier"): _text(value, "criterion")
            for key, value in self.criteria.items()
        }
        inputs = {
            "source": self.source,
            "task": self.task,
            "draft": self.draft,
            "criteria": json.dumps(criteria, sort_keys=True, ensure_ascii=False),
        }
        return {
            "author": _text(self.author, "author"),
            **{
                key: sha256(_text(value, key).encode("utf-8")).hexdigest()
                for key, value in inputs.items()
            },
        }


ReviewStatus = Literal["pass", "revise", "unresolved"]


def validate_review(target: ReviewTarget, record: Mapping[str, object]) -> ReviewStatus:
    """Validate a review against independently supplied inputs.

    The caller supplies observed identities. This check establishes coverage,
    exact quotations and revision identity. Semantic judgments remain with
    the reviewer. A changed input requires a new review.

    Parameters
    ----------
    target : ReviewTarget
        Current source, task, draft, author and criteria.
    record : Mapping[str, object]
        Input binding, reviewer identity and one judgment per criterion.

    Returns
    -------
    ReviewStatus
        Unresolved questions take priority over requested changes.

    Raises
    ------
    CommandError
        The record is incomplete, inconsistent or bound to other inputs.
    """
    if set(record) != {"binding", "reviewer", "checks"} or record["binding"] != target.binding():
        raise CommandError("Review does not match the current inputs.")
    reviewer = _text(record["reviewer"], "reviewer")
    if reviewer.strip() == target.author.strip():
        raise CommandError("The reviewer must be independent of the author.")
    checks = record["checks"]
    if not isinstance(checks, dict) or checks.keys() != target.criteria.keys():
        raise CommandError("Review must cover exactly the required criteria.")
    statuses = set()
    for key, check in checks.items():
        if not isinstance(check, dict) or set(check) != {"status", "source", "draft", "reason"}:
            raise CommandError(f"Invalid judgment for {key}.")
        status = check["status"]
        if status not in ("pass", "revise", "unresolved"):
            raise CommandError(f"Invalid status for {key}.")
        _text(check["reason"], f"reason for {key}")
        source = _text(check["source"], f"source quotation for {key}")
        if source not in target.source:
            raise CommandError(f"Source quotation for {key} is absent.")
        draft = check["draft"]
        if draft is None and status != "pass":
            # An omitted requirement has no corresponding draft passage.
            statuses.add(status)
            continue
        if _text(draft, f"draft quotation for {key}") not in target.draft:
            raise CommandError(f"Draft quotation for {key} is absent.")
        statuses.add(status)
    if "unresolved" in statuses:
        return "unresolved"
    if "revise" in statuses:
        return "revise"
    return "pass"
