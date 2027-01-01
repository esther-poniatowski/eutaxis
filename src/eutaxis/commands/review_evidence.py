"""Bind independent judgments to exact inputs without interpreting their merit."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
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
class ReviewObligation:
    """A declared expectation and the draft excerpts where it must be checked.

    The reference quotes the source or a promise in the draft. Each step
    bounds its own evidence. A missing step has a null excerpt and cannot pass.
    Set required to False for an additional question. Its answer is recorded
    without a status. Reconcile its evidence with the required judgments at
    the same step before accepting the criterion verdict.
    Set require_excerpt for a required judgment that must cite an existing
    step even when the outcome is revise or unresolved.

    >>> item = ReviewObligation("Preserve the backup", "source", "Keep it", {"restore": "Copy it"})
    >>> item.steps["restore"]
    'Copy it'
    """

    expectation: str
    origin: Literal["source", "draft"]
    reference: str
    steps: dict[str, str | None]
    required: bool = True
    require_excerpt: bool = False


@dataclass(frozen=True)
class ReviewTarget:
    """The trusted inputs to one review, independent of host and domain.

    A criterion can require named draft passages in document order. The
    reviewer supplies a mapping of names to literal excerpts for that
    criterion. A missing passage can be null only for a non-passing check.
    Other criteria retain the single-quotation format. Optional obligations
    require a trace keyed by obligation and step. Each traced criterion must
    have a required obligation. Each additional answer must reconcile its
    evidence with every required judgment for that step.
    """

    author: str
    source: str
    task: str
    draft: str
    criteria: Mapping[str, str]
    passages: Mapping[str, tuple[str, ...]] | None = None
    obligations: Mapping[str, Mapping[str, ReviewObligation]] | None = None

    def obligation_inputs(self) -> dict:
        """Validate and serialize the required evidence independently of the reviewer."""
        if self.obligations is None:
            return {}
        if (not isinstance(self.obligations, Mapping) or not self.obligations
                or not self.obligations.keys() <= self.criteria.keys()):
            raise CommandError("Obligations must refer to declared criteria.")
        result = {}
        for key, items in self.obligations.items():
            if not isinstance(items, Mapping) or not items:
                raise CommandError(f"Expected obligations for {key}.")
            if not any(isinstance(item, ReviewObligation) and item.required is True
                       for item in items.values()):
                raise CommandError(f"Expected a required obligation for {key}.")
            result[key] = {}
            for name, item in items.items():
                _text(name, "obligation identifier")
                if (not isinstance(item, ReviewObligation) or item.origin not in ("source", "draft")
                        or type(item.required) is not bool or type(item.require_excerpt) is not bool):
                    raise CommandError(f"Invalid obligation {name}.")
                if item.require_excerpt and not item.required:
                    raise CommandError(f"Only required judgments can mandate citations for {name}.")
                _text(item.expectation, f"expectation for {name}")
                origin = self.source if item.origin == "source" else self.draft
                if _text(item.reference, f"reference for {name}") not in origin:
                    raise CommandError(f"Reference for {name} is absent from {item.origin}.")
                if not isinstance(item.steps, dict) or not item.steps:
                    raise CommandError(f"Expected steps for {name}.")
                cursor = 0
                for step, excerpt in item.steps.items():
                    _text(step, "step identifier")
                    if excerpt is None:
                        if item.require_excerpt:
                            raise CommandError(f"Missing step for mandatory citation {name}.{step}.")
                        continue
                    passage = _text(excerpt, f"excerpt for {name}.{step}")
                    start = self.draft.find(passage, cursor)
                    if start < 0:
                        raise CommandError(f"Step {name}.{step} is absent or out of order.")
                    cursor = start + len(passage)
                result[key][name] = asdict(item)
                if not item.require_excerpt:
                    del result[key][name]["require_excerpt"]
                if item.required:
                    del result[key][name]["required"]
                else:
                    for step in item.steps:
                        if not _required_at_step(items, step):
                            raise CommandError(f"No required judgment for {key}.{name}.{step}.")
        return result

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
        if self.passages is not None:
            if not isinstance(self.passages, Mapping) or not self.passages.keys() <= criteria.keys():
                raise CommandError("Passage requirements must refer to declared criteria.")
            for key, names in self.passages.items():
                if not isinstance(names, tuple) or not names:
                    raise CommandError(f"Expected ordered passage names for {key}.")
                if len({_text(name, "passage name") for name in names}) != len(names):
                    raise CommandError(f"Duplicate passage name for {key}.")
            inputs["passages"] = json.dumps(dict(self.passages), sort_keys=True, ensure_ascii=False)
        if self.obligations is not None:
            inputs["obligations"] = json.dumps(self.obligation_inputs(), ensure_ascii=False)
            if any(not item.required for items in self.obligations.values() for item in items.values()):
                inputs["reconciliation"] = "required-step-effects-v1"
        return {
            "author": _text(self.author, "author"),
            **{
                key: sha256(_text(value, key).encode("utf-8")).hexdigest()
                for key, value in inputs.items()
            },
        }


ReviewStatus = Literal["pass", "revise", "unresolved"]


def _outcome(statuses: set[ReviewStatus]) -> ReviewStatus:
    """Keep uncertainty visible even when another step needs repair."""
    if "unresolved" in statuses:
        return "unresolved"
    if "revise" in statuses:
        return "revise"
    return "pass"


def _required_at_step(items: Mapping[str, ReviewObligation], step: str) -> set[str]:
    """Derive affected judgments from the trusted declaration."""
    return {name for name, item in items.items() if item.required and step in item.steps}


def _reconcile(items: Mapping[str, ReviewObligation], trace: dict, key: str) -> None:
    """Reject missing comparisons or a finding inconsistent with a required judgment."""
    for name, item in items.items():
        if item.required:
            continue
        for step in item.steps:
            effects = trace[name][step]["reconcile"]
            location = f"{key}.{name}.{step}"
            if not isinstance(effects, dict) or effects.keys() != _required_at_step(items, step):
                raise CommandError(f"Reconcile every required judgment at {location}.")
            for obligation, effect in effects.items():
                status = trace[obligation][step]["status"]
                if effect not in ("consistent", "conflict", "uncertain"):
                    raise CommandError(f"Invalid reconciliation for {location}.{obligation}.")
                if (effect == "conflict" and status == "pass") or (
                    effect == "uncertain" and status != "unresolved"
                ):
                    raise CommandError(f"Unreconciled finding at {location}.{obligation}.")


def _validate_trace(items: Mapping[str, ReviewObligation], trace: object, key: str) -> ReviewStatus:
    """Require evidence for every step and aggregate only required judgments."""
    if not isinstance(trace, dict) or trace.keys() != items.keys():
        raise CommandError(f"Expected exactly the obligations for {key}.")
    statuses = set()
    for name, item in items.items():
        steps = trace[name]
        if not isinstance(steps, dict) or steps.keys() != item.steps.keys():
            raise CommandError(f"Expected exactly the steps for {key}.{name}.")
        for step, excerpt in item.steps.items():
            row = steps[step]
            location = f"{key}.{name}.{step}"
            fields = {"status", "draft", "reason"} if item.required else {"draft", "reason", "reconcile"}
            if not isinstance(row, dict) or set(row) != fields:
                raise CommandError(f"Invalid judgment for {location}.")
            if item.required:
                status = row["status"]
                if status not in ("pass", "revise", "unresolved"):
                    raise CommandError(f"Invalid status for {location}.")
                statuses.add(status)
            _text(row["reason"], f"reason for {location}")
            quote = row["draft"]
            if item.require_excerpt and quote is None:
                raise CommandError(f"Missing mandatory step citation for {location}.")
            if quote is not None or row.get("status") == "pass":
                if excerpt is None or _text(quote, f"quotation for {location}") not in excerpt:
                    raise CommandError(f"Missing or misplaced evidence for {location}.")
    _reconcile(items, trace, key)
    return _outcome(statuses)


def _validate_draft(
    target: ReviewTarget, key: str, evidence: object, *, allow_missing: bool
) -> None:
    """Locate quotations in order, without reusing any characters within a check."""
    names = (target.passages or {}).get(key)
    if names is None:
        if evidence is None and allow_missing:
            return
        if _text(evidence, f"draft quotation for {key}") not in target.draft:
            raise CommandError(f"Draft quotation for {key} is absent.")
        return
    if not isinstance(evidence, dict) or evidence.keys() != set(names):
        raise CommandError(f"Expected exactly the named passages for {key}.")
    cursor = 0
    seen: set[str] = set()
    for name in names:
        value = evidence[name]
        if value is None and allow_missing:
            continue
        quote = _text(value, f"draft quotation for {key}.{name}")
        if quote in seen:
            raise CommandError(f"Repeated draft quotation for {key}.{name}.")
        start = target.draft.find(quote, cursor)
        if start < 0:
            raise CommandError(f"Draft quotation for {key}.{name} is absent or out of order.")
        seen.add(quote)
        cursor = start + len(quote)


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
        items = (target.obligations or {}).get(key)
        fields = {"status", "source", "draft", "reason"}
        if items is not None:
            fields.add("trace")
        if not isinstance(check, dict) or set(check) != fields:
            raise CommandError(f"Invalid judgment for {key}.")
        status = check["status"]
        if status not in ("pass", "revise", "unresolved"):
            raise CommandError(f"Invalid status for {key}.")
        _text(check["reason"], f"reason for {key}")
        source = _text(check["source"], f"source quotation for {key}")
        if source not in target.source:
            raise CommandError(f"Source quotation for {key} is absent.")
        _validate_draft(target, key, check["draft"], allow_missing=status != "pass")
        if items is not None and _validate_trace(items, check["trace"], key) != status:
            raise CommandError(f"Status for {key} conflicts with its trace.")
        statuses.add(status)
    return _outcome(statuses)
