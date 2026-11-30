"""Exercise machine staging with a consumer layout independent of any host."""

import json
import os
from pathlib import Path

import pytest

from specs.prepare_machine_release import (
    PayloadDirectory,
    main,
    payload_digest,
    read_payload,
)
from specs.prepare_release_capsule import Predecessor, prepare_bundle
from tests.test_lock_cli import _invoke, _write_workspace


@pytest.fixture
def staging_inputs(tmp_path: Path) -> tuple[list[str], Path, Path, Path]:
    """Build a real two-capsule chain with replacement, addition and retirement."""
    workspace = tmp_path / "workspace"
    manifest = _write_workspace(workspace)
    lock = _invoke(workspace, manifest)
    assert lock.exit_code == 0
    (workspace / "lock.json").write_bytes(lock.stdout_bytes)
    plan = tmp_path / "compiler-plan.json"
    for name in ("old", "retire", "new", "add", "ledger", "distribution"):
        (tmp_path / name).write_text(name)
    plan.write_text(
        json.dumps(
            {
                "outputs": {"published/start": "old", "published/old": "retire"},
                "goldens": {},
                "accountability-ledger": "ledger",
                "distribution": "distribution",
            }
        )
    )
    previous = tmp_path / "previous"
    predecessor = prepare_bundle(workspace, manifest, "lock.json", plan, previous)
    plan.write_text(
        json.dumps(
            {
                "outputs": {"published/start": "new", "published/add": "add"},
                "distribution": "distribution",
            }
        )
    )
    candidate = tmp_path / "release"
    capsule = prepare_bundle(
        workspace,
        manifest,
        "lock.json",
        plan,
        candidate,
        predecessor=Predecessor(previous, predecessor),
    )
    baseline = tmp_path / "machine"
    (baseline / "system/launch").mkdir(parents=True)
    (baseline / "system/launch/start").write_text("old")
    (baseline / "system/launch/start").chmod(0o751)
    baseline.chmod(0o750)
    (baseline / "system").chmod(0o710)
    (baseline / "system/empty").mkdir()
    (baseline / "system/empty").chmod(0o700)
    (baseline / "obsolete.txt").write_text("retire")
    (baseline / "private.txt").write_text("keep")
    (baseline / "private.txt").chmod(0o640)
    mapping = tmp_path / "mapping.json"
    mapping.write_text(
        json.dumps(
            [
                {"target": "published/start", "path": "system/launch/start"},
                {"target": "published/add", "path": "reference/new.txt", "mode": 0o644},
                {"target": "published/old", "path": "obsolete.txt"},
            ]
        )
    )
    output = tmp_path / "staged"
    return (
        [
            "--baseline",
            str(baseline),
            "--baseline-digest",
            payload_digest(read_payload(baseline)),
            "--bundle",
            str(candidate),
            "--capsule",
            capsule,
            "--predecessor",
            predecessor,
            "--plan",
            str(mapping),
            "--output",
            str(output),
        ],
        baseline,
        mapping,
        output,
    )


def test_prepare_machine_release(
    staging_inputs: tuple[list[str], Path, Path, Path],
) -> None:
    """Preserve modes and unselected bytes while staging the reviewed changes."""
    args, baseline, _, output = staging_inputs
    original = read_payload(baseline)
    prior_umask = os.umask(0o077)
    try:
        assert main(args) == 0
    finally:
        os.umask(prior_umask)
    candidate = read_payload(output / "payload")
    assert candidate["system/launch/start"].content == b"new"
    assert candidate["system/launch/start"].mode == 0o751
    assert candidate["reference/new.txt"].mode == 0o644
    assert "obsolete.txt" not in candidate
    assert candidate["private.txt"] == original["private.txt"]
    assert candidate["."] == PayloadDirectory(0o750)
    assert candidate["system"] == PayloadDirectory(0o710)
    assert candidate["system/empty"] == PayloadDirectory(0o700)
    assert read_payload(baseline) == original
    review = json.loads((output / "review.json").read_bytes())
    assert review["payload-digest"] == payload_digest(candidate)
    assert review["replace"] == ["system/launch/start"]
    assert review["add"] == ["reference/new.txt"]
    assert review["remove"] == ["obsolete.txt"]
    assert review["preserve"] == ["private.txt"]
    with pytest.raises(SystemExit):
        main(args)


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("drift", "baseline payload digest differs"),
        ("directory-mode", "baseline payload digest differs"),
        ("predecessor", "does not name the expected predecessor"),
        ("missing", "lack a mapping"),
        ("alias", "spellings collide"),
        ("link", "private.txt"),
        ("wrong-path", "differs from portable predecessor"),
    ],
)
def test_reject_invalid_machine_preparation(
    staging_inputs: tuple[list[str], Path, Path, Path],
    fault: str,
    message: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failed check publishes no candidate."""
    args, baseline, mapping, output = staging_inputs
    rows = json.loads(mapping.read_bytes())
    if fault == "drift":
        (baseline / "private.txt").chmod(0o600)
    elif fault == "directory-mode":
        (baseline / "system/empty").chmod(0o750)
    elif fault == "predecessor":
        args[args.index("--predecessor") + 1] = "sha256:" + "0" * 64
    elif fault == "missing":
        rows.pop()
    elif fault == "alias":
        rows[1]["path"] = "SYSTEM/new.txt"
    elif fault == "wrong-path":
        rows[0]["path"] = "private.txt"
    else:
        (baseline / "private.txt").unlink()
        (baseline / "private.txt").symlink_to(baseline / "obsolete.txt")
    mapping.write_text(json.dumps(rows))
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 1
    assert message in capsys.readouterr().err
    assert not output.exists()
