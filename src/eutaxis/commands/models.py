"""Data containers for the commands subsystem.

A "command" is rendered as an **Agent Skill artifact**: a directory whose
canonical entrypoint is ``SKILL.md``, optionally accompanied by
agent-specific sibling files (e.g. ``agents/openai.yaml`` for Codex). The
multi-file artifact model is needed because Codex skills require the
parent directory name to equal the ``name`` field, and Codex carries UI
metadata / invocation policy / tool dependencies in the sibling
``agents/openai.yaml`` file rather than in ``SKILL.md`` frontmatter.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ActionSpec:
    """Optional shell-backed action carried by a command source."""

    kind: str
    """Action kind. Only ``"shell"`` is supported in v1."""

    template: str
    """Templated command string with ``{{ var }}`` placeholders."""


@dataclass(frozen=True)
class TargetsSpec:
    """Per-source allow/deny list of adapter names.

    An empty ``include`` tuple means "all registered adapters".
    """

    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def admits(self, adapter_name: str) -> bool:
        """Return whether the lists let the adapter receive the artifact.

        Examples
        --------
        >>> TargetsSpec(exclude=("codex",)).admits("claude")
        True
        >>> TargetsSpec(include=("codex",)).admits("claude")
        False
        """
        if self.include and adapter_name not in self.include:
            return False
        return adapter_name not in self.exclude


@dataclass(frozen=True)
class SiblingSkill:
    """Another source compiled from the same configuration, as a link target."""

    name: str
    """Name of the skill, which is also the name of its directory."""

    targets: TargetsSpec
    """Adapters that receive the skill; a link to it from an adapter that
    does not receive it falls back to the absolute source path."""


@dataclass(frozen=True)
class AdapterPassthrough:
    """Adapter-specific overrides declared in the source frontmatter.

    The author may inject extra YAML keys into the rendered ``SKILL.md``
    frontmatter (``frontmatter``) and extra sibling files (``files``)
    alongside the entrypoint.
    """

    frontmatter: dict[str, object] = field(default_factory=dict)
    """Extra keys merged into the rendered ``SKILL.md`` frontmatter.
    Values are emitted verbatim by the YAML dumper."""

    files: dict[str, str] = field(default_factory=dict)
    """Sibling file contents keyed by POSIX-style relative path
    (e.g. ``"agents/openai.yaml"``). Templated against the same context
    as the body."""


@dataclass(frozen=True)
class CommandSource:
    """Configured or discovered Skill source."""

    name: str
    """Slug used for the artifact directory and the invocation symbol."""

    description: str
    """One-line summary surfaced by ``commands list`` and the agent's
    skill picker."""

    invocation: tuple[str, ...]
    """Permitted invocation routes. Allowed members: ``"user"`` (user
    invokes explicitly via ``/<name>`` on Claude or ``$<name>`` on
    Codex) and ``"model"`` (the model picks the skill from its
    description). At least one route is required. When ``"model"`` is
    absent, Claude emits ``disable-model-invocation: true`` and Codex
    emits ``policy.allow_implicit_invocation: false``; when ``"model"``
    is present, both flags are omitted (the platform defaults permit
    both routes)."""

    failure_mode: str
    """Silent-failure classification. ``"silent"`` if violation produces
    irreversible state mutation; ``"visible"`` if the defect is
    reviewable. See [failure-mode-as-source-field] ADR for the author
    checklist. The compiler refuses to emit a skill that admits model
    invocation (``"model"`` in ``invocation``) from a ``silent`` source,
    and a skill from a ``silent`` source whose ``required_visibility``
    is ``pre-invocation``."""

    scope_default: str
    """Default install scope: ``"user"`` or ``"project"``."""

    targets: TargetsSpec
    """Adapter allow/deny list."""

    action: ActionSpec | None
    """Optional shell-backed action."""

    body: str
    """Markdown body, with ``{{ var }}`` placeholders still present."""

    required_visibility: str | None = None
    """Required for ``silent`` sources only. ``"pre-invocation"`` if the
    rule must be visible before deciding which procedure applies;
    ``"pre-action"`` if explicit invocation can load the rule before the
    first irreversible action. Must be ``None`` for ``visible``
    sources."""

    model_activation_reason: str | None = None
    """Optional for ``silent`` sources only. A non-empty reason why the
    author accepts model-judgment activation for the source.
    Its presence admits a ``silent`` source in a Skill whose invocation
    includes ``"model"``, whatever its ``required_visibility``. See the
    [model-activation-of-silent-sources] ADR."""

    argument_hint: str = ""
    """Optional ``argument-hint`` value (UX hint, e.g. ``"[--all]"``)."""

    adapters: dict[str, AdapterPassthrough] = field(default_factory=dict)
    """Per-adapter frontmatter and sibling files. Keyed by adapter name."""

    overrides: dict[str, dict] = field(default_factory=dict)
    """Per-adapter overrides for first-class fields (only
    ``action.template`` is honored today)."""

    disclosure: str = "inline"
    """Layout of the compiled skill. ``"inline"`` emits the whole body in
    ``SKILL.md``; ``"progressive"`` emits an index of the rules in
    ``SKILL.md`` and one file per rule under ``rules/``. See
    :mod:`eutaxis.commands.disclosure`."""

    source_path: Path = Path()
    """Path to the source Markdown file on disk."""

    body_start_line: int = 1
    """Line of the source file on which ``body`` starts, used to locate
    diagnostics in the authored file."""

    sibling_skills: dict[Path, SiblingSkill] = field(default_factory=dict)
    """Sources compiled from the same configuration, keyed by normalized
    source path. The renderer rewrites a relative link to one of them into a
    link to its ``SKILL.md``. Empty for a source discovered from a layered
    directory."""

    layer: str = "builtin"
    """Discovery layer: ``"builtin"``, ``"user"``, ``"project"``, or
    ``"config"`` (for sources loaded from an instruction-assembly
    configuration rather than a layered directory)."""

    literal_body: bool = False
    """Keep an authenticated structured projection free of Markdown source transforms."""

    contract_file: ArtifactFile | None = None
    resources: tuple[ArtifactFile, ...] = ()
    declaration_members: tuple[str, ...] = ()
    """Root and effective declarations in a structured projection."""


@dataclass(frozen=True)
class ArtifactFile:
    """One file inside a rendered skill artifact directory.

    ``relative_path`` is POSIX-style and relative to the artifact root
    (e.g. ``"SKILL.md"``, ``"agents/openai.yaml"``,
    ``".eutaxis-owned.json"``).
    """

    relative_path: str
    content: str


@dataclass(frozen=True)
class SkillRenderInput:
    """Adapter-neutral content required to assemble one Agent Skill."""

    name: str
    description: str
    scope: str
    invocation: tuple[str, ...]
    entrypoint_body: str
    contract_file: ArtifactFile | None
    resources: tuple[ArtifactFile, ...]
    adapter_passthrough: Mapping[str, AdapterPassthrough]


@dataclass(frozen=True)
class RenderedArtifact:
    """One Skill input rendered for an adapter as a multi-file artifact.

    Files always include the entrypoint ``SKILL.md`` (whose frontmatter
    carries the ``x-eutaxis-owned`` hash) and the
    ``.eutaxis-owned.json`` sidecar. Adapter-specific siblings (e.g.
    ``agents/openai.yaml``) may also be present.
    """

    name: str
    adapter: str
    scope: str
    """Host publication scope: ``"user"`` or ``"project"``."""
    files: tuple[ArtifactFile, ...]
    content_hash: str
    warnings: tuple[str, ...] = ()
    """Defects found while rendering, such as a relative link whose target
    does not exist. They do not enter the content hash."""


@dataclass(frozen=True)
class InstallRecord:
    """One row of the install manifest.

    ``path`` is the artifact **directory**, not a single file.
    """

    name: str
    adapter: str
    scope: str
    path: Path
    content_hash: str
    installed_at: str
