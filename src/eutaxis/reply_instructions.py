"""Render one reply instruction body in each host's native format."""

import yaml

from eutaxis.command_hooks import Host


def render_reply_instructions(
    host: Host, body: str, *, name: str, description: str,
) -> str:
    """Project one instruction body into a host's native format."""
    body = body.strip()
    if not body:
        raise ValueError("Reply instructions must not be empty")
    if host == "codex":
        return body + "\n"
    if host != "claude":
        raise ValueError(f"Unknown reply instruction host: {host}")
    metadata = yaml.safe_dump({
        "name": name, "description": description, "keep-coding-instructions": True,
    }, sort_keys=False)
    return f"---\n{metadata}---\n\n{body}\n"
