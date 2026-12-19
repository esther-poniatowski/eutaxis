from dataclasses import replace
from pathlib import Path

import pytest

from eutaxis.commands import delegation, get_adapter
from eutaxis.commands.delegation import (
    RequiredResource,
    RequiredSkill,
    SkillDelivery,
    prepare_required_skills,
    require_skill_delivery,
)
from eutaxis.commands.exceptions import CommandError
from eutaxis.commands.models import CommandSource, TargetsSpec
from eutaxis.commands.rendering import render_command
from eutaxis.instructions.models import InstructionConfig


@pytest.fixture
def required():
    return RequiredSkill(
        "review", "rendered-revision", Path("review/SKILL.md"),
        "---\nname: review\n---\n\nCheck the governing evidence.\n",
    )


@pytest.mark.parametrize("view", ["entrypoint", "body"])
def test_accepts_exact_content_before_action(required, view):
    observed = SkillDelivery("review", 1, view, getattr(required, view))
    require_skill_delivery((required,), (observed,), before=2)


@pytest.mark.parametrize("position", [2, 3])
def test_same_event_or_late_load_does_not_satisfy_deadline(required, position):
    observed = SkillDelivery("review", position, "body", required.body)
    with pytest.raises(CommandError, match="No pre-action delivery"):
        require_skill_delivery((required,), (observed,), before=2)


def test_rejects_stale_content_even_when_the_name_matches(required):
    observed = SkillDelivery("review", 1, "body", "The old version.")
    with pytest.raises(CommandError, match="different revision"):
        require_skill_delivery((required,), (observed,), before=2)


def test_progressive_skill_requires_each_exact_route_file_before_action(required):
    resource = RequiredResource(Path("review/rules/evidence.md"), "Check the primary record.\n")
    skill = replace(required, route="record-review", resources=(resource,))
    entrypoint = SkillDelivery("review", 1, "body", skill.body)
    expected = SkillDelivery("review", 2, "file", resource.content, resource.path)
    require_skill_delivery((skill,), (entrypoint, expected), before=3)
    with pytest.raises(CommandError, match="No pre-action delivery"):
        require_skill_delivery((skill,), (entrypoint,), before=3)
    with pytest.raises(CommandError, match="No pre-action delivery"):
        require_skill_delivery((skill,), (entrypoint, expected), before=2)
    with pytest.raises(CommandError, match="different revision"):
        require_skill_delivery((skill,), (entrypoint, replace(expected, content="Old rule.")), before=3)


@pytest.mark.parametrize("host", ["codex", "claude"])
def test_preparation_binds_native_tree_and_rejects_changed_install(host, tmp_path, monkeypatch):
    source = CommandSource(
        name="review",
        description="Review a record.",
        invocation=("model", "user"),
        failure_mode="visible",
        scope_default="user",
        targets=TargetsSpec(),
        action=None,
        body="Check the governing evidence.\n",
    )
    adapter = get_adapter(host)
    monkeypatch.setattr(delegation, "load_configured_skill_sources", lambda _: [source])
    rendered = render_command(source, adapter, project_root=tmp_path, home=tmp_path)
    directory = adapter.artifact_dir("review", "project", home=tmp_path, project_root=tmp_path)
    for file in rendered.files:
        target = directory / file.relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(file.content)
    kwargs = {"scope": "project", "project_root": tmp_path, "home": tmp_path}
    config = InstructionConfig(root=tmp_path, config_path=tmp_path / "eutaxis.yml")
    (skill,) = prepare_required_skills(config, ("review",), adapter, **kwargs)
    assert skill.revision == rendered.content_hash
    with pytest.raises(CommandError, match="Expected one configured Skill"):
        prepare_required_skills(config, ("unknown",), adapter, **kwargs)
    monkeypatch.setattr(
        delegation,
        "load_configured_skill_sources",
        lambda _: [replace(source, invocation=("user",))],
    )
    with pytest.raises(CommandError, match="requires user invocation"):
        prepare_required_skills(config, ("review",), adapter, **kwargs)
    monkeypatch.setattr(delegation, "load_configured_skill_sources", lambda _: [source])
    skill.path.write_text("Wrong installed Skill revision.\n")
    with pytest.raises(CommandError, match="differs from the rendered artifact"):
        prepare_required_skills(config, ("review",), adapter, **kwargs)
