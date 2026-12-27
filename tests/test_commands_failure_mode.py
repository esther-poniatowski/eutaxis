"""Tests for the failure-mode gate (ADR failure-mode-as-source-field)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from eutaxis.commands import (
    FailureModeError,
    check_failure_mode,
    get_adapter,
    load_sources,
    render_command,
)
from eutaxis.commands.exceptions import CommandRenderError
from eutaxis.commands.models import CommandSource, TargetsSpec
from eutaxis.commands.rendering import ENTRYPOINT_FILENAME


def _make_source(
    *,
    invocation: tuple[str, ...],
    failure_mode: str,
    required_visibility: str | None = None,
) -> CommandSource:
    return CommandSource(
        name="rs",
        description="test rule set",
        invocation=invocation,
        failure_mode=failure_mode,
        required_visibility=required_visibility,
        scope_default="user",
        targets=TargetsSpec(),
        action=None,
        body="body\n",
    )


def test_check_failure_mode_rejects_silent_with_model_invocation() -> None:
    src = _make_source(
        invocation=("model", "user"),
        failure_mode="silent",
        required_visibility="pre-action",
    )
    with pytest.raises(FailureModeError, match="model invocation"):
        check_failure_mode(src)


def test_check_failure_mode_rejects_pre_invocation_user_only() -> None:
    src = _make_source(
        invocation=("user",),
        failure_mode="silent",
        required_visibility="pre-invocation",
    )
    with pytest.raises(FailureModeError, match="pre-invocation"):
        check_failure_mode(src)


def test_check_failure_mode_allows_silent_user_only_pre_action() -> None:
    src = _make_source(
        invocation=("user",),
        failure_mode="silent",
        required_visibility="pre-action",
    )
    check_failure_mode(src)  # no raise


def test_check_failure_mode_allows_visible_anywhere() -> None:
    for invocation in (("user",), ("model",), ("model", "user")):
        src = _make_source(invocation=invocation, failure_mode="visible")
        check_failure_mode(src)  # no raise


def test_check_failure_mode_wraps_invalid_classification() -> None:
    src = _make_source(invocation=("user",), failure_mode="mixed")
    with pytest.raises(FailureModeError, match="unknown failure mode"):
        check_failure_mode(src)


def test_render_command_refuses_silent_with_model_invocation(
    tmp_path: Path,
) -> None:
    src = _make_source(
        invocation=("model", "user"),
        failure_mode="silent",
        required_visibility="pre-action",
    )
    with pytest.raises(FailureModeError):
        render_command(src, get_adapter("claude"), project_root=tmp_path, home=tmp_path)


def test_model_and_user_invocation_renders_without_disable_invocation(
    tmp_path: Path,
) -> None:
    src_path = tmp_path / ".eutaxis" / "commands" / "rs.md"
    src_path.parent.mkdir(parents=True)
    src_path.write_text(
        "---\nname: rs\ndescription: d\ninvocation: [model, user]\n"
        "failure-mode: visible\n---\nbody\n",
        encoding="utf-8",
    )
    sources = load_sources(home=tmp_path, project_root=tmp_path)
    src = next(s for s in sources if s.name == "rs")

    artifact = render_command(
        src, get_adapter("claude"), project_root=tmp_path, home=tmp_path
    )
    skill = next(
        f.content for f in artifact.files if f.relative_path == ENTRYPOINT_FILENAME
    )
    assert "disable-model-invocation" not in skill


def test_model_and_user_invocation_codex_omits_policy(tmp_path: Path) -> None:
    src_path = tmp_path / ".eutaxis" / "commands" / "rs.md"
    src_path.parent.mkdir(parents=True)
    src_path.write_text(
        "---\nname: rs\ndescription: d\ninvocation: [model, user]\n"
        "failure-mode: visible\n---\nbody\n",
        encoding="utf-8",
    )
    sources = load_sources(home=tmp_path, project_root=tmp_path)
    src = next(s for s in sources if s.name == "rs")

    artifact = render_command(
        src, get_adapter("codex"), project_root=tmp_path, home=tmp_path
    )
    paths = {f.relative_path for f in artifact.files}
    # No derived policy file when 'model' is among the permitted routes.
    assert "agents/openai.yaml" not in paths


def _write_source(tmp_path: Path, frontmatter: str) -> Path:
    src_path = tmp_path / ".eutaxis" / "commands" / "rs.md"
    src_path.parent.mkdir(parents=True, exist_ok=True)
    src_path.write_text(
        f"---\nname: rs\ndescription: d\n{frontmatter}---\nbody\n", encoding="utf-8"
    )
    return src_path


def test_loader_reads_the_model_activation_reason(tmp_path: Path) -> None:
    _write_source(
        tmp_path,
        "invocation: [model, user]\nfailure-mode: silent\n"
        "required-visibility: pre-invocation\n"
        "model-activation-reason: The description names every governed operation.\n",
    )
    src = next(
        s for s in load_sources(home=tmp_path, project_root=tmp_path) if s.name == "rs"
    )
    assert (
        src.model_activation_reason == "The description names every governed operation."
    )

    check_failure_mode(src)  # no raise
    artifact = render_command(
        src, get_adapter("claude"), project_root=tmp_path, home=tmp_path
    )
    skill = next(
        f.content for f in artifact.files if f.relative_path == ENTRYPOINT_FILENAME
    )
    assert "disable-model-invocation" not in skill
    assert "model-activation-reason" not in skill


def test_loader_rejects_a_non_string_reason(tmp_path: Path) -> None:
    _write_source(
        tmp_path,
        "invocation: [model]\nfailure-mode: silent\nrequired-visibility: pre-action\n"
        "model-activation-reason: [a, b]\n",
    )
    with pytest.raises(CommandRenderError, match="must be a string"):
        load_sources(home=tmp_path, project_root=tmp_path)


def test_check_failure_mode_rejects_the_opt_in_without_model_route() -> None:
    src = replace(
        _make_source(
            invocation=("user",),
            failure_mode="silent",
            required_visibility="pre-action",
        ),
        model_activation_reason="The description names every governed operation.",
    )
    with pytest.raises(FailureModeError, match="model-activation-reason"):
        check_failure_mode(src)


def test_check_failure_mode_rejects_the_opt_in_on_visible_source() -> None:
    src = replace(
        _make_source(invocation=("model",), failure_mode="visible"),
        model_activation_reason="The description names every governed operation.",
    )
    with pytest.raises(FailureModeError, match="only to silent-failure"):
        check_failure_mode(src)
