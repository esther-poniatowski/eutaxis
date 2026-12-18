"""Project a resolved procedure or rule set into the configured Skill pipeline."""

from pathlib import Path

from ..commands.adapters import AgentAdapter
from ..commands.models import CommandSource, RenderedArtifact
from ..commands.rendering import render_literal_skill
from ._structured_skill_common import record_error, require_manifest
from ._structured_skill_rendering_common import check_budgets, require_positive_budget
from .external_resolution import ExternalResolutionResult, _issued_external_resolution_state
from .models import ProcedureDeclaration, RuleSetDeclaration
from .structured_rule_skill import plan_structured_rule_skill
from .structured_rule_skill_rendering import configured_rule_skill_source
from .structured_skill import plan_structured_skill
from .structured_skill_rendering import configured_procedure_skill_source


def project_configured_skill(
    resolution: ExternalResolutionResult, source_path: Path,
) -> CommandSource:
    """Select the authenticated root's planner and detach its render input."""
    state = _issued_external_resolution_state(resolution).resolution
    manifest_record = state.manifest_record
    manifest = require_manifest(manifest_record)
    selected = tuple(
        identifier for section in manifest.sections for identifier in section.declarations
    )
    if len(selected) != 1:
        record_error(
            manifest_record, ("sections",), "a structured Skill must select exactly one root"
        )
    root = state.registry.records[selected[0]].declaration
    if isinstance(root, ProcedureDeclaration):
        return configured_procedure_skill_source(plan_structured_skill(resolution), source_path)
    if isinstance(root, RuleSetDeclaration):
        return configured_rule_skill_source(plan_structured_rule_skill(resolution), source_path)
    record_error(manifest_record, ("sections",), f"unsupported structured Skill root {root.id!r}")


def render_bounded_skill(
    source: CommandSource, adapter: AgentAdapter, *,
    entrypoint_max_bytes: int, artifact_max_bytes: int,
) -> RenderedArtifact:
    """Apply explicit review limits to the same render used by configured sync."""
    require_positive_budget(entrypoint_max_bytes, "entrypoint-max-bytes")
    require_positive_budget(artifact_max_bytes, "artifact-max-bytes")
    artifact = render_literal_skill(source, adapter)
    check_budgets(
        artifact, entrypoint_max_bytes=entrypoint_max_bytes,
        artifact_max_bytes=artifact_max_bytes,
    )
    return artifact
