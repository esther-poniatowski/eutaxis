"""Exercise the native hook contract without starting a shell."""

import json
import shlex
from io import BytesIO, StringIO

import pytest

from eutaxis.command_hooks import (
    dispatch_pre_tool_use,
    launch_pre_tool_use,
    render_pre_tool_use,
)

LAUNCHER = ["/opt/venv/bin/python", "-m", "eutaxis.command_hooks"]


@pytest.mark.parametrize("host", ["codex", "claude"])
def test_render_pre_tool_use(host):
    argv = ["/opt/hook bin/guard", "literal;argument"]
    config = render_pre_tool_use(
        host, argv, launcher=LAUNCHER, handler_timeout=5, timeout=7, block_on_failure=True,
    )
    entry, = config["hooks"]["PreToolUse"]
    assert entry["matcher"] == "Bash"
    handler, = entry["hooks"]
    assert shlex.split(handler["command"]) == [*LAUNCHER, "--handler-timeout", "5", "--", *argv]
    assert handler["timeout"] == 7
    assert handler["onFailure"] == "block"


@pytest.mark.parametrize("host, argv, timeout", [
    ("other", ["/bin/sh"], 7),
    ("claude", ["relative"], 7),
    ("codex", ["/bin/sh"], 0),
])
def test_render_rejects_bad_registration(host, argv, timeout):
    with pytest.raises(ValueError):
        render_pre_tool_use(
            host, argv, launcher=LAUNCHER, handler_timeout=5, timeout=timeout,
            block_on_failure=False,
        )


@pytest.mark.parametrize("reason", [None, "Denied by consumer policy"])
def test_dispatch_preserves_host_permissions_or_denies(reason):
    raw = json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "Bash",
        "tool_input": {"command": "printf 'a | b'"},
    })

    def policy(command):
        assert command == "printf 'a | b'"
        return reason

    output = StringIO()
    dispatch_pre_tool_use(policy, StringIO(raw), output)
    result = json.loads(output.getvalue())
    if reason is None:
        assert result == {}
    else:
        assert result["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert result["hookSpecificOutput"]["permissionDecisionReason"] == reason


@pytest.mark.parametrize("raw", ["{", "[]", '{"hook_event_name":"Stop"}',
    '{"hook_event_name":"PreToolUse","tool_name":"Write","tool_input":{"command":"ls"}}'])
def test_dispatch_denies_unusable_events(raw):
    output = StringIO()

    def policy(_command):
        pytest.fail("Invalid hook input reached the policy")

    dispatch_pre_tool_use(policy, StringIO(raw), output)
    assert json.loads(output.getvalue())["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_dispatch_preserves_handler_failure():
    raw = '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"ls"}}'

    def fail(_command):
        raise RuntimeError("handler unavailable")

    with pytest.raises(RuntimeError, match="handler unavailable"):
        dispatch_pre_tool_use(fail, StringIO(raw), StringIO())


@pytest.mark.parametrize("response", [
    "",
    "{",
    "{broken}",
    "{}\n{}",
    "null",
    "[]",
    '{"hookSpecificOutput":null}',
    '{"hookSpecificOutput":null,"hookSpecificOutput":null}',
    '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow"}}',
    '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",'
    '"permissionDecisionReason":"reason","updatedInput":{}}}',
])
def test_launcher_explicitly_denies_invalid_output(response):
    output = StringIO()
    handler = ["/bin/sh", "-c", 'printf %s "$1"', "guard", response] if response else [
        "/bin/sh", "-c", ":",
    ]
    launch_pre_tool_use(handler, BytesIO(), output, timeout=5)
    result = json.loads(output.getvalue())["hookSpecificOutput"]
    assert result["permissionDecision"] == "deny"
    assert "invalid response" in result["permissionDecisionReason"]


@pytest.mark.parametrize("handler, reason", [
    (["/bin/sh", "-c", "printf '{}'; exit 1"], "could not run successfully"),
    (["/bin/sh", "-c", "sleep 3"], "timed out"),
])
def test_launcher_denies_handler_failure(handler, reason):
    output = StringIO()
    launch_pre_tool_use(handler, BytesIO(), output, timeout=1)
    result = json.loads(output.getvalue())["hookSpecificOutput"]
    assert result["permissionDecision"] == "deny"
    assert reason in result["permissionDecisionReason"]


def test_launcher_denies_missing_handler(tmp_path):
    output = StringIO()
    launch_pre_tool_use([str(tmp_path / "missing")], BytesIO(), output, timeout=5)
    result = json.loads(output.getvalue())["hookSpecificOutput"]
    assert result["permissionDecision"] == "deny"
    assert "could not run successfully" in result["permissionDecisionReason"]


@pytest.mark.parametrize("response", [
    {},
    {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "Policy denial",
    }},
])
def test_launcher_relays_request_and_safe_response(response):
    output = StringIO()
    request = BytesIO(json.dumps(response).encode())
    launch_pre_tool_use(["/bin/cat"], request, output, timeout=5)
    assert json.loads(output.getvalue()) == response


def test_render_requires_absolute_launcher():
    with pytest.raises(ValueError, match="absolute executables"):
        render_pre_tool_use(
            "claude", ["/bin/cat"], launcher=["python"],
            handler_timeout=5, timeout=7, block_on_failure=True,
        )


def test_render_requires_room_for_the_handler_deadline():
    with pytest.raises(ValueError, match="below the host timeout"):
        render_pre_tool_use(
            "claude", ["/bin/cat"], launcher=LAUNCHER,
            handler_timeout=7, timeout=7, block_on_failure=True,
        )
