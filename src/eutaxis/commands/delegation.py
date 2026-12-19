"""Bind delegated Skill requirements to the native rendered revision."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from ..instructions.models import InstructionConfig
from .adapters import AgentAdapter
from .exceptions import CommandError
from .installer import verify_artifact
from .loader import load_configured_skill_sources
from .loading_unit_publication import artifact_file, prepare_published_loading_units
from .names import is_skill_name
from .rendering import ENTRYPOINT_FILENAME, render_command


@dataclass(frozen=True)
class RequiredResource:
    """One file selected from the published loading route."""

    path: Path
    content: str


@dataclass(frozen=True)
class RequiredSkill:
    """The reviewed artifact identity and the instruction bytes a child must receive."""

    name: str
    revision: str
    path: Path
    entrypoint: str
    route: str | None = None
    resources: tuple[RequiredResource, ...] = ()

    @property
    def body(self) -> str:
        """Return the native loading view of a host that omits frontmatter."""
        _, separator, body = self.entrypoint.removeprefix("---\n").partition("\n---\n")
        if not separator:
            raise CommandError(f"Missing generated frontmatter for Skill {self.name!r}.")
        return body.strip("\n")


@dataclass(frozen=True)
class SkillDelivery:
    """One host observation from the acting session, in trace order."""

    name: str
    position: int
    view: Literal["entrypoint", "body", "file"]
    content: str
    path: Path | None = None


def prepare_required_skills(
    config: InstructionConfig,
    names: Sequence[str],
    adapter: AgentAdapter,
    *,
    scope: str,
    project_root: Path,
    home: Path,
    installation_root: Path | None = None,
    routes: Mapping[str, str] | None = None,
) -> tuple[RequiredSkill, ...]:
    """Resolve authorized references and check complete installed Skill trees.

    The caller chooses the Skills and the deadline. This operation derives the
    expected revisions through ordinary publication and has no session effects.
    """
    if not all(is_skill_name(name) for name in names) or len(set(names)) != len(names):
        raise CommandError("Required Skill names must be distinct Skill slugs.")
    routes = routes or {}
    if routes.keys() - set(names):
        raise CommandError("A delegated route must belong to a required Skill.")
    if not names:
        return ()
    sources = load_configured_skill_sources(config)
    published, publications = prepare_published_loading_units(
        config, sources, [adapter], project_root=project_root, home=home
    )
    targets = {}
    for source in published:
        if source.targets.admits(adapter.name):
            if source.name in targets:
                raise CommandError(f"Ambiguous configured Skill {source.name!r} for {adapter.name}.")
            targets[source.name] = source

    checked = {}

    def verified(name):
        if name not in checked:
            rendered = render_command(
                targets[name], adapter, project_root=project_root, home=home
            )
            directory = verify_artifact(
                replace(rendered, scope=scope),
                adapter,
                scope=scope,
                project_root=installation_root or project_root,
                home=home,
            )
            checked[name] = (rendered, directory)
        return checked[name]

    required = []
    for name in names:
        source = targets.get(name)
        if source is None:
            raise CommandError(f"Expected one configured Skill {name!r} for {adapter.name}.")
        if "model" not in source.invocation:
            raise CommandError(f"Skill {name!r} requires user invocation.")
        route = routes.get(name)
        if source.disclosure != "inline" and route is None:
            raise CommandError(f"Skill {name!r} needs a declared loading route for delegated work.")
        rendered, directory = verified(name)
        resources = []
        if route is not None:
            matches = [row for row in publications if row.name == route and row.owner == name]
            if len(matches) != 1:
                raise CommandError(f"Unknown published route {route!r} for Skill {name!r}.")
            publication = matches[0]
            owner_entry = f"{name}/{ENTRYPOINT_FILENAME}"
            selected = (
                f"{name}/{publication.route_path}",
                *(f"{name}/{path}" for path in publication.batch_paths),
                *publication.content_files,
            )
            for path in dict.fromkeys(selected):
                if path == owner_entry:
                    continue
                member, relative = path.split("/", 1)
                if "model" not in targets[member].invocation:
                    raise CommandError(f"Route {route!r} references user-invoked Skill {member!r}.")
                artifact, member_directory = verified(member)
                resources.append(
                    RequiredResource(member_directory / relative, artifact_file(artifact, relative))
                )
        required.append(
            RequiredSkill(
                name, rendered.content_hash, directory / ENTRYPOINT_FILENAME,
                artifact_file(rendered, ENTRYPOINT_FILENAME), route, tuple(resources),
            )
        )
    return tuple(required)


def require_skill_delivery(
    required: Sequence[RequiredSkill],
    observed: Iterable[SkillDelivery],
    *,
    before: int,
) -> None:
    """Require each reviewed instruction view in the child's pre-action trace."""
    expected = {skill.name: skill for skill in required}
    files = {
        (skill.name, resource.path): resource.content
        for skill in required for resource in skill.resources
    }
    received = set()
    for delivery in observed:
        if delivery.position >= before or delivery.name not in expected:
            continue
        skill = expected[delivery.name]
        key = (delivery.name, delivery.path)
        if delivery.path is not None:
            if key not in files:
                continue
            if delivery.view != "file":
                raise CommandError(f"Route file {delivery.path} requires the complete file view.")
            content = files[key].strip("\n")
        elif delivery.view == "entrypoint":
            content = skill.entrypoint.strip("\n")
        elif delivery.view == "body":
            content = skill.body
        else:
            raise CommandError(f"Unknown delivery view for Skill {skill.name!r}.")
        if delivery.content.strip("\n") != content:
            raise CommandError(f"Child received a different revision of {delivery.path or skill.name!s}.")
        received.add(key)
    needed = {(name, None) for name in expected} | files.keys()
    missing = sorted(str(path or name) for name, path in needed - received)
    if missing:
        raise CommandError(f"No pre-action delivery for: {', '.join(sorted(missing))}.")
