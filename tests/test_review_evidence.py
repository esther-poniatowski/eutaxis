"""Exercise review coverage, provenance and invalidation independently of a host."""

from dataclasses import replace

import pytest

from eutaxis.commands.exceptions import CommandError
from eutaxis.commands.review_evidence import ReviewTarget, validate_review


@pytest.fixture
def target():
    """Provide one source and an artifact with a single required condition."""
    return ReviewTarget("author", "Stop on error.", "Explain the rule.", "Stop on error.", {"scope": "Check the condition."})


@pytest.fixture
def record(target):
    """Bind the reviewer to the initial artifact."""
    return {
        "binding": target.binding(), "reviewer": "reviewer",
        "checks": {"scope": {
            "status": "pass", "source": "on error", "draft": "Stop", "reason": "The condition is present.",
        }},
    }


@pytest.mark.parametrize("change", [
    {"author": "other"}, {"source": "Stop on error.\n"}, {"task": "Explain the rule. "},
    {"draft": "Stop on error. Resume anyway."}, {"criteria": {"scope": "Check all conditions."}},
])
def test_changed_input_invalidates_review(target, record, change):
    """Reject stale decisions even when the quoted passages still match."""
    assert validate_review(target, record) == "pass"
    with pytest.raises(CommandError, match="current inputs"):
        validate_review(replace(target, **change), record)


def test_rejects_self_review_and_missing_criteria(target, record):
    """Require independent identity and complete coverage."""
    with pytest.raises(CommandError, match="independent"):
        validate_review(target, {**record, "reviewer": " author "})
    with pytest.raises(CommandError, match="exactly"):
        validate_review(target, {**record, "checks": {}})


@pytest.mark.parametrize("key, value", [
    ("source", "invented"), ("draft", "invented"), ("reason", " "), ("status", "approved"),
    ("draft", None), ("source", None),
])
def test_rejects_unverifiable_judgment(target, record, key, value):
    """A positive decision must locate evidence on both sides."""
    record["checks"]["scope"][key] = value
    with pytest.raises(CommandError):
        validate_review(target, record)


def test_omissions_and_unresolved_questions_are_not_passes(target, record):
    """A missing passage can be reported without inventing a draft quote."""
    record["checks"]["scope"].update(status="revise", draft=None, reason="Add the stop condition.")
    assert validate_review(target, record) == "revise"
    record["checks"]["scope"]["status"] = "unresolved"
    assert validate_review(target, record) == "unresolved"
