"""Render native command hooks and validate responses from shell policies."""

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO, Literal, TextIO, TypedDict

Host = Literal["codex", "claude"]
ShellPolicy = Callable[[str], str | None]


class NativeDenial(TypedDict):
    """The native response fields a command guard can set."""

    hookEventName: Literal["PreToolUse"]
    permissionDecision: Literal["deny"]
    permissionDecisionReason: str


class HookResponse(TypedDict, total=False):
    """A denial or an empty response that defers to native permissions."""

    hookSpecificOutput: NativeDenial


def render_pre_tool_use(
    host: Host,
    handler: Sequence[str],
    *,
    launcher: Sequence[str],
    handler_timeout: int,
    timeout: int,
    block_on_failure: bool,
) -> dict:
    """Render a synchronous shell hook through the validating launcher.

    The launcher argv invokes this module's CLI. Its worker deadline precedes
    the host deadline so it can return a denial when the worker times out.
    The caller qualifies the client and controls installation and trust.

    Examples
    --------
    >>> config = render_pre_tool_use(
    ...     "codex", ["/opt/hooks/bin/guard"],
    ...     launcher=["/opt/venv/bin/python", "-m", "eutaxis.command_hooks"],
    ...     handler_timeout=5, timeout=10, block_on_failure=True,
    ... )
    >>> config["hooks"]["PreToolUse"][0]["matcher"]
    'Bash'
    """
    if host not in ("codex", "claude"):
        raise ValueError(f"Unknown command hook host: {host}")
    _validate_argv(launcher)
    _validate_argv(handler)
    if not 0 < handler_timeout < timeout:
        raise ValueError("The handler timeout must be positive and below the host timeout")
    argv = [*launcher, "--handler-timeout", str(handler_timeout), "--", *handler]
    command = _native_command(argv, timeout)
    if block_on_failure:
        command["onFailure"] = "block"
    return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [command]}]}}


def render_stop_hook(host: Host, command: Sequence[str], *, timeout: int) -> dict:
    """Render a synchronous command that the selected host can call at Stop."""
    if host not in ("codex", "claude"):
        raise ValueError(f"Unknown Stop hook host: {host}")
    _validate_argv(command)
    if type(timeout) is not int or timeout <= 0:
        raise ValueError("Stop hook timeout must be a positive number of seconds")
    return {"hooks": {"Stop": [{"hooks": [_native_command(command, timeout)]}]}}


def _native_command(argv: Sequence[str], timeout: int) -> dict:
    return {"type": "command", "command": shlex.join(argv), "timeout": timeout}


def _validate_argv(argv: Sequence[str]) -> None:
    """Require a literal executable path and safely representable arguments."""
    if not argv or not Path(argv[0]).is_absolute():
        raise ValueError("The hook commands must name absolute executables")
    if any(not argument or "\x00" in argument for argument in argv):
        raise ValueError("Hook arguments must be nonempty and contain no NUL")


def _denial(reason: str) -> HookResponse:
    """Build the same native denial for policy and launcher failures."""
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def dispatch_pre_tool_use(policy: ShellPolicy, source: TextIO, output: TextIO) -> None:
    """Return a native denial for invalid input or a policy denial.

    A policy returns a denial reason or None to defer to native permissions.
    Unexpected policy failures propagate to the launcher.

    Examples
    --------
    >>> from io import StringIO
    >>> event = StringIO(json.dumps({
    ...     "hook_event_name": "PreToolUse", "tool_name": "Bash",
    ...     "tool_input": {"command": "ls"},
    ... }))
    >>> output = StringIO()
    >>> dispatch_pre_tool_use(lambda command: None, event, output)
    >>> output.getvalue().strip()
    '{}'
    """
    try:
        event = json.load(source)
        if event["hook_event_name"] != "PreToolUse":
            raise ValueError("Unexpected hook event")
        if event["tool_name"] != "Bash":
            raise ValueError("Unexpected tool for shell hook")
        command = event["tool_input"]["command"]
        if not isinstance(command, str) or not command.strip():
            raise ValueError("Expected a nonempty shell command")
    except (TypeError, KeyError, ValueError):
        reason = "The command guard could not read the shell request."
    else:
        reason = policy(command)
    print(json.dumps({} if reason is None else _denial(reason)), file=output)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous JSON objects with repeated keys."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate hook response field")
    return fields


def _validate_response(stdout: bytes) -> HookResponse:
    """Accept only a single JSON object that defers or denies."""
    response = json.loads(stdout.decode("utf-8"), object_pairs_hook=_unique_fields)
    if response == {}:
        return {}
    if isinstance(response, dict) and response.keys() == {"hookSpecificOutput"}:
        output = response["hookSpecificOutput"]
        if (
            isinstance(output, dict)
            and output.keys() == NativeDenial.__annotations__.keys()
            and output["hookEventName"] == "PreToolUse"
            and output["permissionDecision"] == "deny"
            and isinstance(reason := output["permissionDecisionReason"], str)
            and reason.strip()
        ):
            return _denial(reason)
    raise ValueError("Unsupported hook response")


def _run_handler(handler: Sequence[str], request: bytes, timeout: int) -> bytes:
    """Capture worker output and terminate its process group on timeout."""
    with subprocess.Popen(
        handler,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as worker:
        try:
            stdout, _ = worker.communicate(request, timeout=timeout)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(worker.pid, signal.SIGKILL)
            raise
        if worker.returncode:
            raise subprocess.CalledProcessError(worker.returncode, handler)
        return stdout


def launch_pre_tool_use(
    handler: Sequence[str], source: BinaryIO, output: TextIO, *, timeout: int
) -> None:
    """Relay one request and emit exactly one safe native response."""
    try:
        _validate_argv(handler)
        if timeout <= 0:
            raise ValueError("Nonpositive handler timeout")
        response = _validate_response(_run_handler(handler, source.read(), timeout))
    except subprocess.TimeoutExpired:
        response = _denial("The Eutaxis command guard handler timed out.")
    except (OSError, subprocess.SubprocessError):
        response = _denial("The Eutaxis command guard handler could not run successfully.")
    except (ValueError, RecursionError):
        response = _denial("The Eutaxis command guard handler returned an invalid response.")
    print(json.dumps(response), file=output)


def main() -> None:
    """Serve one synchronous PreToolUse request from the native host."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handler-timeout", type=int, required=True)
    parser.add_argument("handler", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    handler = args.handler[1:] if args.handler[:1] == ["--"] else args.handler
    launch_pre_tool_use(handler, sys.stdin.buffer, sys.stdout, timeout=args.handler_timeout)


if __name__ == "__main__":
    main()
