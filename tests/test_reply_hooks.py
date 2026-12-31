"""Test host projections for one instruction body and one Stop command."""

import shlex

import pytest
import yaml

from eutaxis.command_hooks import render_stop_hook
from eutaxis.reply_instructions import render_reply_instructions


def test_native_instruction_formats_share_the_body():
    body = "The output reports the measured prefix."
    metadata = {"name": "Measured", "description": "Use measured properties."}
    claude = render_reply_instructions("claude", body, **metadata)
    _, frontmatter, prose = claude.split("---", 2)
    assert yaml.safe_load(frontmatter) == {**metadata, "keep-coding-instructions": True}
    assert prose.strip() == render_reply_instructions("codex", body, **metadata).strip()


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_stop_hook_has_no_matcher_and_preserves_argv(host):
    argv = ["/opt/bin/runner", "text with spaces", "'literal'"]
    group, = render_stop_hook(host, argv, timeout=15)["hooks"]["Stop"]
    assert set(group) == {"hooks"}
    command, = group["hooks"]
    assert command["type"] == "command"
    assert command["timeout"] == 15
    assert shlex.split(command["command"]) == argv


def test_stop_rejects_nonabsolute_command():
    with pytest.raises(ValueError, match="absolute executable"):
        render_stop_hook("codex", ["runner"], timeout=15)
