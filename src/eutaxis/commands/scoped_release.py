"""Publish reviewed versions of existing Skill trees without reconciling others."""

from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from .exceptions import CommandError
from .models import InstallRecord
from .registry import Registry
from .synchronization import (
    SkillTargetObservation,
    _atomic_exchange,
    _observe_skill_target,
    _reject_aliased_or_overlapping_targets,
    _require_stable_stat,
)


@dataclass(frozen=True)
class SkillReleaseSnapshot:
    """Bind a reviewed directory to its complete contents and modes."""

    path: Path
    observation: SkillTargetObservation

    @classmethod
    def capture(cls, path: Path) -> SkillReleaseSnapshot:
        """Observe a regular tree for comparison with independent review evidence."""
        _require_canonical(path)
        observation = _observe_skill_target(path)
        if observation.kind != "directory":
            raise CommandError(f"Missing reviewed Skill tree: {path}")
        return cls(path, observation)


@dataclass(frozen=True)
class ScopedSkillTarget:
    """Describe both reviewed versions of one existing registered Skill."""

    predecessor: InstallRecord
    successor_content_hash: str
    before: SkillReleaseSnapshot
    after: SkillReleaseSnapshot
    retention_directory: Path

    @property
    def path(self) -> Path:
        """Return the caller's exact installed location."""
        return self.predecessor.path


_Row = dict[str, object]
_RegistryKey = tuple[object, object, object, object]


@dataclass(frozen=True)
class _RegistrySnapshot:
    """Keep the original bytes and mode for a guarded exchange."""

    content: bytes
    mode: int


class ScopedSkillRelease:
    """Converge only explicitly selected, already-owned Skill trees and rows.

    The caller validates review provenance, target ownership, and reader
    exclusion for the entire call. Hold the Skill deployment and registry
    locks, and any lock protecting the ownership decision, while operating.
    A process interruption can leave reviewed versions mixed. Retry apply or
    rollback under the same reader exclusion. An unreviewed version blocks both.

    Use a retention directory on the same filesystem as its target, outside
    all affected Skill roots. Displaced files are retained for review, including
    files written through descriptors opened before an exchange.
    """

    def __init__(
        self, registry: Registry, targets: Sequence[ScopedSkillTarget]
    ) -> None:
        """Bind the registry and exact target set without touching installed files."""
        self.registry_path = registry.path
        self.targets = tuple(targets)
        if not self.targets:
            raise ValueError("A scoped Skill release needs at least one target")
        installed = (self.registry_path, *(target.path for target in self.targets))
        snapshots = tuple(
            snapshot.path
            for target in self.targets
            for snapshot in (target.before, target.after)
        )
        _reject_aliased_or_overlapping_targets((*installed, *snapshots))
        for path in (*installed, *snapshots):
            _require_canonical(path)
        for target in self.targets:
            root = target.retention_directory
            _require_canonical(root)
            for other in self.targets:
                discovery = other.path.parent
                if root == discovery or discovery in root.parents:
                    raise CommandError(
                        f"Retention directory is inside a Skill discovery root: {root}"
                    )
            if any(
                path == root or path in root.parents
                for path in (*installed, *snapshots)
            ):
                raise CommandError(
                    f"Retention directory overlaps release content: {root}"
                )
            for snapshot in (target.before, target.after):
                if snapshot.observation.kind != "directory":
                    raise ValueError(
                        f"Scoped releases require complete trees: {snapshot.path}"
                    )

        identities = {
            _row_key(_record_row(target.predecessor)) for target in self.targets
        }
        if len(identities) != len(self.targets):
            raise CommandError(
                "A scoped Skill release contains duplicate registry identities"
            )

    def verify(self, phase: Literal["before", "after"]) -> None:
        """Check that the complete selected population matches one release side."""
        _require_phase(phase)
        registry = _read_registry(self.registry_path)
        rows = _decode_registry(registry)
        if self._rows_for_phase(rows, phase) != rows:
            raise CommandError(
                f"Installed Skill registry does not match the {phase} release"
            )
        for target in self.targets:
            expected = target.after if phase == "after" else target.before
            if _observe_skill_target(target.path) != expected.observation:
                raise CommandError(
                    f"Installed Skill tree does not match the {phase} release: {target.path}"
                )
        if _read_registry(self.registry_path) != registry:
            raise CommandError("Registry changed during scoped verification")

    def transition(self, phase: Literal["before", "after"]) -> tuple[Path, ...]:
        """Publish the selected phase and return paths holding displaced files."""
        _require_phase(phase)
        registry = _read_registry(self.registry_path)
        rows = _decode_registry(registry)
        updated = self._rows_for_phase(rows, phase)
        observed = {
            target.path: _observe_skill_target(target.path) for target in self.targets
        }
        for target in self.targets:
            if observed[target.path] not in (
                target.before.observation,
                target.after.observation,
            ):
                raise CommandError(
                    f"Unreviewed Skill tree blocks scoped publication: {target.path}"
                )

        stages = []
        for target in self.targets:
            expected = target.after if phase == "after" else target.before
            if observed[target.path] == expected.observation:
                continue
            if _observe_skill_target(expected.path) != expected.observation:
                raise CommandError(f"Reviewed tree changed: {expected.path}")
            stage = _stage_path(target.path, target.retention_directory)
            shutil.copytree(expected.path, stage, symlinks=True)
            if _observe_skill_target(stage) != expected.observation:
                raise CommandError(
                    f"Staged Skill tree differs from the review: {stage}"
                )
            _flush_tree(stage)
            stages.append(
                (
                    stage,
                    target.path,
                    observed[target.path],
                    expected.observation,
                    _observe_skill_target,
                )
            )
        if updated != rows:
            stage = _stage_path(self.registry_path, self.registry_path.parent)
            staged_registry = _RegistrySnapshot(
                (json.dumps(updated, indent=2) + "\n").encode("utf-8"),
                registry.mode,
            )
            stage.write_bytes(staged_registry.content)
            stage.chmod(registry.mode)
            _flush(stage)
            stages.append(
                (stage, self.registry_path, registry, staged_registry, _read_registry)
            )

        for stage, target_path, observation, staged, observe in stages:
            _exchange(stage, target_path, observation, staged, observe)
        self.verify(phase)
        if _decode_registry(_read_registry(self.registry_path)) != updated:
            raise CommandError("Registry changed during scoped publication")
        return tuple(stage for stage, _, _, _, _ in stages)

    def _rows_for_phase(
        self, rows: list[_Row], phase: Literal["before", "after"]
    ) -> list[_Row]:
        """Change only reviewed records, accepting a reviewed partial rollout."""
        updated = list(rows)
        for target in self.targets:
            before = _record_row(target.predecessor)
            key = _row_key(before)
            matches = [index for index, row in enumerate(rows) if _row_key(row) == key]
            if len(matches) != 1:
                raise CommandError(f"Expected one installed record for {target.path}")
            (index,) = matches
            current = rows[index]
            installed_at = current.get("installed_at")
            after = {
                **before,
                "content_hash": target.successor_content_hash,
                "installed_at": installed_at,
            }
            if current != before and (
                current != after
                or not isinstance(installed_at, str)
                or not installed_at
            ):
                raise CommandError(
                    f"Unreviewed registry row blocks scoped publication: {target.path}"
                )
            if phase == "before":
                updated[index] = {**current, **before}
            elif (
                current == before
                and target.successor_content_hash != target.predecessor.content_hash
            ):
                updated[index] = {
                    **current,
                    **after,
                    "installed_at": datetime.now(timezone.utc)
                    .replace(microsecond=0)
                    .isoformat(),
                }
        return updated


def _require_phase(phase: str) -> None:
    """Reject an unknown phase before processing a release."""
    if phase not in {"before", "after"}:
        raise ValueError(f"Unknown scoped Skill release phase: {phase}")


def _record_row(record: InstallRecord) -> _Row:
    """Encode the reviewed record using the installed registry fields."""
    return {**asdict(record), "path": str(record.path)}


def _row_key(row: Mapping[str, object]) -> _RegistryKey:
    """Identify a project Skill by path and a user Skill by name and adapter."""
    scope = row.get("scope")
    return (
        row.get("name"),
        row.get("adapter"),
        scope,
        row.get("path") if scope == "project" else None,
    )


def _require_canonical(path: Path) -> None:
    """Reject relative paths and paths with symlinked components."""
    if path != path.resolve():
        raise CommandError(f"Expected a canonical absolute path: {path}")


def _read_registry(path: Path) -> _RegistrySnapshot:
    """Read a regular registry file and reject replacement during observation."""
    _require_canonical(path)
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        start = os.fstat(stream.fileno())
        if not stat.S_ISREG(start.st_mode):
            raise CommandError(f"Expected a regular Skill registry: {path}")
        content = stream.read()
        _require_stable_stat(start, os.fstat(stream.fileno()), path)
        _require_stable_stat(start, path.lstat(), path)
    return _RegistrySnapshot(content, stat.S_IMODE(start.st_mode))


def _decode_registry(snapshot: _RegistrySnapshot) -> list[_Row]:
    """Decode rows without discarding unrelated fields."""
    try:
        rows = json.loads(snapshot.content)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CommandError(
            f"Cannot read the installed Skill registry: {error}"
        ) from error
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise CommandError("Expected the Skill registry to contain a list of objects")
    return rows


def _stage_path(target: Path, directory: Path) -> Path:
    """Allocate a private stage on the target filesystem."""
    directory.mkdir(exist_ok=True)
    if directory.stat().st_dev != target.lstat().st_dev:
        raise CommandError(
            f"Retention directory is on a different filesystem: {directory}"
        )
    return (
        Path(tempfile.mkdtemp(prefix=".eutaxis-scoped-release-", dir=directory))
        / target.name
    )


def _flush(path: Path) -> None:
    """Make a staged file or directory durable."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _flush_tree(stage: Path) -> None:
    """Flush files and directories from leaves to root."""
    for root, _, files in os.walk(stage, topdown=False):
        directory = Path(root)
        for file in files:
            _flush(directory / file)
        _flush(directory)


_Observation = SkillTargetObservation | _RegistrySnapshot


def _exchange(
    stage: Path,
    target: Path,
    expected: _Observation,
    staged: _Observation,
    observe: Callable[[Path], _Observation],
) -> None:
    """Swap a staged version and retain every version involved in a conflict."""
    _require_canonical(stage)
    _require_canonical(target)
    if observe(target) != expected:
        raise CommandError(f"Competing change before publishing {target}")
    if observe(stage) != staged:
        raise CommandError(
            f"Staged version changed before publishing {target}: {stage}"
        )
    for directory in (stage.parent, stage.parent.parent, target.parent):
        _flush(directory)
    _atomic_exchange(stage, target)
    _flush(stage.parent)
    _flush(target.parent)
    if observe(stage) != expected:
        if observe(target) == staged:
            _atomic_exchange(stage, target)
            _flush(stage.parent)
            _flush(target.parent)
        raise CommandError(
            f"Competing change during publication of {target}; inspect {stage}"
        )
    if observe(target) != staged:
        raise CommandError(
            f"Competing change after publication of {target}; inspect {stage}"
        )
