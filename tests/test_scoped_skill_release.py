"""Verify publication of reviewed Skill trees and selected registry rows."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from eutaxis.commands import (
    CommandError,
    InstallRecord,
    Registry,
    ScopedSkillRelease,
    ScopedSkillTarget,
    SkillReleaseSnapshot,
)


@pytest.fixture
def release(tmp_path: Path):
    """Create one installed Skill, two reviewed trees, and an unrelated row."""
    for name, content in (("before", b"before"), ("after", b"after")):
        tree = tmp_path / name
        tree.mkdir()
        (tree / "SKILL.md").write_bytes(content)
        (tree / "media.bin").write_bytes(b"\x00\xff" + content)
        (tree / "empty").mkdir()
        (tree / "media.bin").chmod(0o640)
    path = tmp_path / "skills" / "example"
    shutil.copytree(tmp_path / "before", path)
    registry = Registry(tmp_path / "state")
    predecessor = InstallRecord(
        name="example",
        adapter="fixture",
        scope="user",
        path=path,
        content_hash="before",
        installed_at="2026-01-01T00:00:00+00:00",
    )
    registry.upsert(predecessor)
    rows = json.loads(registry.path.read_bytes())
    rows.append(
        {"name": "unrelated", "adapter": "fixture", "scope": "user", "extra": ["keep"]}
    )
    registry.path.write_text(json.dumps(rows, indent=2) + "\n")
    target = ScopedSkillTarget(
        predecessor,
        "after",
        SkillReleaseSnapshot.capture(tmp_path / "before"),
        SkillReleaseSnapshot.capture(tmp_path / "after"),
        tmp_path / "retained",
    )
    return registry, target


def test_scoped_release_preserves_full_trees_and_unrelated_records(release):
    registry, target = release
    original = registry.path.read_bytes()
    scoped = ScopedSkillRelease(registry, (target,))
    with registry.mutation_locked():
        scoped.verify("before")
        retained = scoped.transition("after")
        scoped.verify("after")
        assert len(retained) == 2
        assert (retained[0] / "media.bin").read_bytes() == b"\x00\xffbefore"
        assert (target.path / "media.bin").read_bytes() == b"\x00\xffafter"
        assert (target.path / "media.bin").stat().st_mode & 0o777 == 0o640
        assert (target.path / "empty").is_dir()
        assert scoped.transition("after") == ()
        scoped.transition("before")
        scoped.verify("before")
    assert registry.path.read_bytes() == original


def test_scoped_release_rejects_an_unreviewed_target_before_publication(release):
    registry, target = release
    original = registry.path.read_bytes()
    file = target.path / "SKILL.md"
    file.write_text("external edit")
    with registry.mutation_locked(), pytest.raises(
        CommandError, match="Unreviewed Skill tree"
    ):
        ScopedSkillRelease(registry, (target,)).transition("after")
    assert file.read_text() == "external edit"
    assert registry.path.read_bytes() == original
    assert not target.retention_directory.exists()


def test_scoped_release_rejects_retention_inside_discovery_root(release):
    registry, target = release
    invalid = replace(target, retention_directory=target.path.parent / "retained")
    with pytest.raises(CommandError, match="inside a Skill discovery root"):
        ScopedSkillRelease(registry, (invalid,))
