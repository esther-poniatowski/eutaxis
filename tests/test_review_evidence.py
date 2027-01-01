"""Exercise review coverage, provenance and invalidation independently of a host."""

from dataclasses import replace

import pytest

from eutaxis.commands.exceptions import CommandError
from eutaxis.commands.review_evidence import ReviewObligation, ReviewTarget, validate_review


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


@pytest.fixture
def paired_review(target, record):
    """Require two distinct excerpts from the saved draft."""
    target = replace(target, passages={"scope": ("first", "second")})
    record["binding"] = target.binding()
    record["checks"]["scope"]["draft"] = {"first": "Stop", "second": "on error"}
    return target, record


def test_passages_bind_order_and_identity(paired_review):
    """Changing the evidence contract invalidates a previously accepted review."""
    target, record = paired_review
    assert validate_review(target, record) == "pass"
    for requirements in (None, {"scope": ("second", "first")}, {"scope": ("first", "last")}):
        with pytest.raises(CommandError, match="current inputs"):
            validate_review(replace(target, passages=requirements), record)


@pytest.mark.parametrize("evidence", [
    "Stop", None, {"first": "Stop"}, {"first": "Stop", "second": None},
    {"first": "Stop", "second": "Stop"}, {"first": "Stop on", "second": "on error"},
    {"first": "on error", "second": "Stop"}, {"first": "Stop", "second": "unknown"},
    {"first": "Stop", "second": "on error", "extra": "error"},
])
def test_pass_requires_distinct_ordered_excerpts(paired_review, evidence):
    """An incomplete, invented or overlapping citation cannot pass."""
    target, record = paired_review
    record["checks"]["scope"]["draft"] = evidence
    with pytest.raises(CommandError):
        validate_review(target, record)


def test_missing_passage_is_a_finding(paired_review):
    """Preserve a located excerpt even when the second passage is missing."""
    target, record = paired_review
    record["checks"]["scope"].update(status="revise", draft={"first": "Stop", "second": None})
    assert validate_review(target, record) == "revise"


@pytest.mark.parametrize("requirements", [
    {"unlisted": ("one",)}, {"scope": ()}, {"scope": ("one", "one")},
    {"scope": (" ",)}, {"scope": "one"},
])
def test_invalid_passage_requirements(target, requirements):
    """Reject ambiguous evidence contracts before issuing a binding."""
    with pytest.raises(CommandError):
        replace(target, passages=requirements).binding()


@pytest.fixture
def traced_review(target, record):
    """Keep the original promise distinct from the intermediate and final states."""
    obligation = ReviewObligation(
        "Keep the backup available", "source", "Stop on error.",
        {"copy": "Copy the backup.", "restore": "Restore from the copy."},
    )
    target = replace(
        target, draft="Stop on error. Copy the backup. Restore from the copy.",
        obligations={"scope": {"backup": obligation}},
    )
    record["binding"] = target.binding()
    record["checks"]["scope"]["trace"] = {"backup": {
        "copy": {"status": "pass", "draft": "Copy the backup", "reason": "The original remains."},
        "restore": {"status": "pass", "draft": "Restore from the copy", "reason": "Use the copy."},
    }}
    return target, record


def test_obligations_bind_the_declared_expectation(traced_review):
    """A changed expectation invalidates a review even if the draft is identical."""
    target, record = traced_review
    assert validate_review(target, record) == "pass"
    item = target.obligations["scope"]["backup"]
    changed = replace(item, expectation="Keep two copies")
    with pytest.raises(CommandError, match="current inputs"):
        validate_review(replace(target, obligations={"scope": {"backup": changed}}), record)


@pytest.mark.parametrize("change", ["missing", "extra", "wrong-step", "blank", "conflict", "null"])
def test_trace_rejects_incomplete_or_conflicting_passes(traced_review, change):
    """A valid final quotation cannot cover a failed or missing intermediate step."""
    target, record = traced_review
    steps = record["checks"]["scope"]["trace"]["backup"]
    if change == "missing":
        del steps["copy"]
    elif change == "extra":
        steps["unknown"] = steps["copy"]
    elif change == "wrong-step":
        steps["copy"]["draft"] = steps["restore"]["draft"]
    elif change == "blank":
        steps["copy"]["reason"] = " "
    elif change == "conflict":
        steps["copy"]["status"] = "revise"
    else:
        steps["copy"]["draft"] = None
    with pytest.raises(CommandError):
        validate_review(target, record)


def test_missing_step_requires_a_nonpass(traced_review):
    """An absent step can be recorded and held open with a specific reason."""
    target, record = traced_review
    item = target.obligations["scope"]["backup"]
    missing = replace(item, steps={**item.steps, "confirm": None})
    target = replace(target, obligations={"scope": {"backup": missing}})
    record["binding"] = target.binding()
    check = record["checks"]["scope"]
    steps = check["trace"]["backup"]
    steps["confirm"] = {"status": "pass", "draft": None, "reason": "No confirmation."}
    with pytest.raises(CommandError):
        validate_review(target, record)
    steps["confirm"]["status"] = check["status"] = "unresolved"
    steps["copy"]["status"] = "revise"
    assert validate_review(target, record) == "unresolved"


def test_obligation_rejects_invalid_origins_and_step_order(traced_review):
    """Reject fabricated references and an evidence window outside the draft."""
    target, _ = traced_review
    item = target.obligations["scope"]["backup"]
    for changed in (
        replace(item, reference="Absent"), replace(item, origin="task"),
        replace(item, steps={}), replace(item, steps={"copy": "Missing"}),
        replace(item, steps=dict(reversed(item.steps.items()))),
    ):
        with pytest.raises(CommandError):
            replace(target, obligations={"scope": {"backup": changed}}).binding()


@pytest.fixture
def review_with_question(traced_review):
    """Ask about an unpromised secondary copy alongside the required backup."""
    target, record = traced_review
    question = ReviewObligation(
        "Is a second copy needed?", "source", "Stop on error.",
        {"copy": "Copy the backup."}, required=False,
    )
    items = {**target.obligations["scope"], "second": question}
    target = replace(target, obligations={"scope": items})
    record["binding"] = target.binding()
    record["checks"]["scope"]["trace"]["second"] = {
        "copy": {"draft": None, "reason": "The number of copies is open.",
                 "reconcile": {"backup": "consistent"}}
    }
    return target, record


def test_open_question_preserves_required_verdict(review_with_question):
    """An unanswered question neither blocks a pass nor hides a required defect."""
    target, record = review_with_question
    assert validate_review(target, record) == "pass"
    check = record["checks"]["scope"]
    check["trace"]["backup"]["copy"]["status"] = check["status"] = "revise"
    assert validate_review(target, record) == "revise"
    check["trace"]["second"]["copy"]["draft"] = "Copy the backup."
    assert validate_review(target, record) == "revise"


@pytest.mark.parametrize("row", [
    None, {"draft": None, "reason": "", "reconcile": {"backup": "consistent"}},
    {"draft": "Restore", "reason": "Wrong step.", "reconcile": {"backup": "consistent"}},
    {"draft": None, "reason": "Unknown.", "status": "unresolved", "reconcile": {"backup": "consistent"}},
])
def test_question_requires_evidence_without_a_status(review_with_question, row):
    """Reject missing answers, misplaced evidence and attempts to score a question."""
    target, record = review_with_question
    steps = record["checks"]["scope"]["trace"]["second"]
    if row is None:
        del steps["copy"]
    else:
        steps["copy"] = row
    with pytest.raises(CommandError):
        validate_review(target, record)


def test_question_cannot_replace_or_reclassify_a_requirement(review_with_question):
    """Bind the distinction before review and refuse a questions-only criterion."""
    target, record = review_with_question
    items = target.obligations["scope"]
    changed = {**items, "second": replace(items["second"], required=True)}
    with pytest.raises(CommandError, match="current inputs"):
        validate_review(replace(target, obligations={"scope": changed}), record)
    with pytest.raises(CommandError, match="required obligation"):
        replace(target, obligations={"scope": {"second": items["second"]}}).binding()
    with pytest.raises(CommandError, match="Invalid obligation"):
        invalid = {**items, "second": replace(items["second"], required="false")}
        replace(target, obligations={"scope": invalid}).binding()


@pytest.mark.parametrize("effects", [
    None, {}, {"missing": "consistent"}, {"backup": "consistent", "other": "conflict"},
    {"backup": "unknown"}, {"backup": "conflict"}, {"backup": "uncertain"},
])
def test_pass_requires_reconciled_findings(review_with_question, effects):
    """Reject missing comparisons and findings that contradict an asserted pass."""
    target, record = review_with_question
    answer = record["checks"]["scope"]["trace"]["second"]["copy"]
    if effects is None:
        del answer["reconcile"]
    else:
        answer["reconcile"] = effects
    with pytest.raises(CommandError):
        validate_review(target, record)


@pytest.mark.parametrize("effect, status", [("conflict", "revise"), ("uncertain", "unresolved")])
def test_reconciled_finding_updates_required_judgment(review_with_question, effect, status):
    """The reviewer must carry a conflicting answer into the affected step."""
    target, record = review_with_question
    check = record["checks"]["scope"]
    check["trace"]["second"]["copy"]["reconcile"]["backup"] = effect
    check["status"] = check["trace"]["backup"]["restore"]["status"] = status
    with pytest.raises(CommandError, match="Unreconciled"):
        validate_review(target, record)
    check["trace"]["backup"]["copy"]["status"] = status
    assert validate_review(target, record) == status


def test_question_requires_a_comparison_at_its_own_step(review_with_question):
    """A question cannot attach to a step with no applicable mandatory judgment."""
    target, _ = review_with_question
    items = target.obligations["scope"]
    question = replace(items["second"], steps={"check": None})
    with pytest.raises(CommandError, match="No required judgment"):
        replace(target, obligations={"scope": {**items, "second": question}}).binding()


@pytest.mark.parametrize("status", ["pass", "revise", "unresolved"])
def test_required_step_citation_for_every_verdict(traced_review, status):
    """A claim about a present step must cite that step even when it fails."""
    target, record = traced_review
    item = replace(target.obligations["scope"]["backup"], require_excerpt=True)
    target = replace(target, obligations={"scope": {"backup": item}})
    with pytest.raises(CommandError, match="current inputs"):
        validate_review(target, record)
    record["binding"] = target.binding()
    check = record["checks"]["scope"]
    row = check["trace"]["backup"]["copy"]
    row["status"] = check["status"] = status
    assert validate_review(target, record) == status
    row["draft"] = None
    with pytest.raises(CommandError, match="mandatory step citation"):
        validate_review(target, record)
    row["draft"] = "Restore from the copy"
    with pytest.raises(CommandError, match="misplaced evidence"):
        validate_review(target, record)


def test_mandatory_citation_requires_existing_step(traced_review):
    """An absent step cannot supply a quotation under a strict evidence contract."""
    target, _ = traced_review
    item = target.obligations["scope"]["backup"]
    for changed in (
        replace(item, require_excerpt=True, steps={"copy": None}),
        replace(item, require_excerpt="true"),
        replace(item, required=False, require_excerpt=True),
    ):
        with pytest.raises(CommandError):
            replace(target, obligations={"scope": {"backup": item, "other": changed}}).binding()
