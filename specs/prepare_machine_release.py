"""Stage verified successor files against a reviewed machine payload."""

from __future__ import annotations

import argparse
import json
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unicodedata import normalize

from jsonschema.exceptions import ValidationError

from eutaxis.commands.synchronization import _atomic_rename_noreplace
from eutaxis.declarations.acquisition_paths import normalized_relative_path
from eutaxis.declarations.byte_carriers import _trusted_directory_from_workspace_path
from eutaxis.declarations.canonical_json import _unique_object, jcs_bytes
from eutaxis.declarations.exceptions import (
    AcquisitionContractError,
    ByteCarrierError,
    DeclarationError,
    FacetRegistryError,
)

from .release_activation_store import Release, digest_name, read_file, read_release
from .verify_release_capsule import _digest


@dataclass(frozen=True)
class PayloadFile:
    """Capture one payload file's bytes and permission bits."""

    content: bytes
    mode: int

    def record(self) -> dict[str, str | int]:
        """Return the file attributes bound by the review."""
        return {"kind": "file", "sha256": _digest(self.content), "mode": self.mode}


@dataclass(frozen=True)
class PayloadDirectory:
    """Retain a directory, including its mode and possible emptiness."""

    mode: int

    def record(self) -> dict[str, str | int]:
        """Return the attributes bound by the review."""
        return {"kind": "directory", "mode": self.mode}


Payload = Mapping[str, PayloadFile | PayloadDirectory]


@dataclass(frozen=True)
class TargetMapping:
    """Bind a portable file coordinate to a machine payload path."""

    target: str
    path: str
    mode: int | None = None


@dataclass(frozen=True)
class DerivedTarget:
    """Bind a portable target to full files rendered by the consumer."""

    target: str
    files: Mapping[str, PayloadFile]


def _walk_error(error: OSError) -> None:
    """Propagate filesystem errors while enumerating the baseline."""
    raise error


def _tree_entries(root: Path) -> dict[str, os.stat_result]:
    """Enumerate regular entries and retain their filesystem identities."""
    entries = {".": root.lstat()}
    if not stat.S_ISDIR(entries["."].st_mode):
        raise ValueError(f"Expected a payload directory: {root}")
    for directory, subdirs, files in os.walk(root, onerror=_walk_error):
        for name in (*subdirs, *files):
            path = Path(directory) / name
            metadata = path.lstat()
            if not (stat.S_ISDIR(metadata.st_mode) or stat.S_ISREG(metadata.st_mode)):
                raise ValueError(f"Expected a regular payload entry: {path}")
            relative = normalized_relative_path(
                path.relative_to(root).as_posix(), allow_dot=False
            )
            entries[relative] = metadata
    return entries


def _metadata_identity(metadata: os.stat_result) -> tuple[int, ...]:
    """Compare change-sensitive metadata while ignoring read-induced atime."""
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_mode,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def read_payload(root: Path) -> Payload:
    """Capture a complete tree through a retained directory."""
    root = root.absolute()
    with _trusted_directory_from_workspace_path(str(root)) as workspace:
        with workspace.retain_directory(".") as directory:
            entries = _tree_entries(root)
            if (entries["."].st_dev, entries["."].st_ino) != (
                directory.identity.device,
                directory.identity.inode,
            ):
                raise ValueError("Payload root changed during preparation")
            observations = [
                directory.read_authoritative(name)
                for name, metadata in sorted(entries.items())
                if stat.S_ISREG(metadata.st_mode)
            ]
            for observation in observations:
                directory.verify(observation)
                expected = entries[observation.path]
                observed = observation.before
                if _metadata_identity(expected) != (
                    observed.device,
                    observed.inode,
                    observed.mode,
                    observed.size,
                    observed.modified_ns,
                    observed.changed_ns,
                ):
                    raise ValueError(f"Payload observation changed: {observation.path}")
            if {
                key: _metadata_identity(value)
                for key, value in _tree_entries(root).items()
            } != {key: _metadata_identity(value) for key, value in entries.items()}:
                raise ValueError("Payload tree changed during preparation")
            payload: dict[str, PayloadFile | PayloadDirectory] = {
                name: PayloadDirectory(stat.S_IMODE(metadata.st_mode))
                for name, metadata in entries.items()
                if stat.S_ISDIR(metadata.st_mode)
            }
            payload.update(
                {
                    item.path: PayloadFile(item.data, stat.S_IMODE(item.before.mode))
                    for item in observations
                }
            )
            return MappingProxyType(payload)


def payload_digest(payload: Payload) -> str:
    """Bind all payload paths, bytes and permission bits."""
    return _digest(jcs_bytes({name: entry.record() for name, entry in payload.items()}))


def _validate_paths(directories: set[str], files: set[str]) -> None:
    """Reject file overlaps and case- or normalization-equivalent components."""
    spellings: dict[str, str] = {}
    file_identities = {normalize("NFD", path).casefold() for path in files}
    for path in sorted((directories | files) - {"."}):
        for item in (PurePosixPath(path), *PurePosixPath(path).parents[:-1]):
            name = item.as_posix()
            identity = normalize("NFD", name).casefold()
            if spellings.setdefault(identity, name) != name:
                raise ValueError(f"Payload path spellings collide: {name!r}")
            if (name != path or name in directories) and identity in file_identities:
                raise ValueError(f"Payload path requires a file as a parent: {name!r}")


def read_mappings(plan: Path) -> tuple[TargetMapping, ...]:
    """Read the exact target mapping supplied by the consumer."""
    content = read_file(plan)
    if content is None:
        raise FileNotFoundError(plan)
    rows = json.loads(content, object_pairs_hook=_unique_object)
    if not isinstance(rows, list):
        raise ValueError("The mapping plan must contain a JSON array")
    mappings = []
    for row in rows:
        if not isinstance(row, dict) or set(row) not in (
            {"target", "path"},
            {"target", "path", "mode"},
        ):
            raise ValueError(
                "Each mapping requires target and path, with an optional mode"
            )
        mode = row.get("mode")
        if "mode" in row and (type(mode) is not int or not 0 <= mode <= 0o777):
            raise ValueError("Mapping mode must be an integer in the range 0 to 511")
        mappings.append(
            TargetMapping(
                normalized_relative_path(row["target"], allow_dot=False),
                normalized_relative_path(row["path"], allow_dot=False),
                mode,
            )
        )
    return tuple(mappings)


def _candidate_payload(
    baseline: Payload,
    successor: Release,
    mappings: tuple[TargetMapping, ...],
    derived: tuple[DerivedTarget, ...],
) -> Payload:
    """Overlay explicitly mapped changes onto the complete machine baseline."""
    by_path = {row.path: row for row in mappings}
    if len(by_path) != len(mappings):
        raise ValueError("Multiple mappings write the same payload path")
    portable_before, portable_after = successor.baseline, successor.targets
    changed_targets = {
        name
        for name in portable_before.keys() | portable_after.keys()
        if portable_before.get(name) != portable_after.get(name)
    }
    direct_targets = {row.target for row in mappings}
    derived_targets = {row.target for row in derived}
    if len(derived_targets) != len(derived) or derived_targets & direct_targets:
        raise ValueError("A derived target must have exactly one projection")
    if missing := changed_targets - direct_targets - derived_targets:
        raise ValueError(f"Changed portable targets lack a mapping: {sorted(missing)}")
    directories = {
        path for path, entry in baseline.items() if isinstance(entry, PayloadDirectory)
    }
    candidate = dict(baseline)
    mapped_paths = set(by_path)
    for projection in derived:
        if projection.target not in changed_targets or not projection.files:
            raise ValueError(
                "A derived projection must supply files for a changed target"
            )
        for path, file in projection.files.items():
            normalized_relative_path(path, allow_dot=False)
            if path in mapped_paths:
                raise ValueError("Multiple mappings write the same payload path")
            mapped_paths.add(path)
            candidate[path] = file
    _validate_paths(directories, (set(baseline) - directories) | mapped_paths)
    for path, row in by_path.items():
        if row.target not in portable_after:
            raise ValueError(f"Unknown portable target: {row.target!r}")
        previous = baseline.get(path)
        if isinstance(previous, PayloadDirectory):
            raise ValueError(f"Machine target is a directory: {path!r}")
        if (
            row.target in portable_before
            and (None if previous is None else previous.content)
            != portable_before[row.target]
        ):
            raise ValueError(
                f"Machine baseline differs from portable predecessor: {path!r}"
            )
        content = portable_after[row.target]
        if content is None:
            if row.mode is not None:
                raise ValueError(f"A retired target cannot specify a mode: {path!r}")
            candidate.pop(path, None)
        else:
            mode = (
                row.mode
                if row.mode is not None
                else (previous.mode if previous is not None else None)
            )
            if mode is None:
                raise ValueError(f"New payload file requires a mode: {path!r}")
            candidate[path] = PayloadFile(content, mode)
    for path in sorted(candidate):
        if path == ".":
            continue
        for parent in reversed(PurePosixPath(path).parents):
            name = parent.as_posix()
            if name not in candidate:
                ancestor = candidate[parent.parent.as_posix()]
                assert isinstance(ancestor, PayloadDirectory)
                candidate[name] = ancestor
    return MappingProxyType(candidate)


def write_payload(root: Path, payload: Payload) -> None:
    """Materialize snapshot entries and modes in a new private tree."""
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    directories = []
    for name, entry in sorted(payload.items()):
        target = root / name
        if isinstance(entry, PayloadDirectory):
            if name != ".":
                target.mkdir(mode=0o700)
                target.chmod(0o700)
            directories.append((target, entry.mode))
        else:
            with target.open("xb") as stream:
                stream.write(entry.content)
            target.chmod(entry.mode)
    for path, mode in reversed(directories):
        path.chmod(mode)


def require_output_path(output: Path, *input_roots: Path) -> None:
    """Require a vacant destination outside the input trees."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output already exists: {output}")
    destination = PurePosixPath(normalize("NFD", str(output.resolve())).casefold())
    for input_root in input_roots:
        input_path = PurePosixPath(
            normalize("NFD", str(input_root.resolve())).casefold()
        )
        if destination.is_relative_to(input_path):
            raise ValueError("Output must be outside each input tree")


def stage_machine_payload(
    baseline: Payload,
    baseline_digest: str,
    successor: Release,
    predecessor: str,
    mappings: tuple[TargetMapping, ...],
    output: Path,
    *,
    derived: tuple[DerivedTarget, ...] = (),
) -> dict[str, object]:
    """Stage one successor against the exact reviewed baseline snapshot."""
    digest_name(baseline_digest)
    digest_name(predecessor)
    if successor.predecessor != predecessor:
        raise ValueError("Capsule does not name the expected predecessor")
    if payload_digest(baseline) != baseline_digest:
        raise ValueError(
            "Machine baseline payload digest differs from the reviewed digest"
        )
    after = _candidate_payload(baseline, successor, mappings, derived)
    before_files = {
        name: entry
        for name, entry in baseline.items()
        if isinstance(entry, PayloadFile)
    }
    after_files = {
        name: entry for name, entry in after.items() if isinstance(entry, PayloadFile)
    }
    changed = {
        name
        for name in before_files.keys() | after_files.keys()
        if before_files.get(name) != after_files.get(name)
    }
    review: dict[str, object] = {
        "capsule": successor.address,
        "predecessor": predecessor,
        "baseline-digest": baseline_digest,
        "payload-digest": payload_digest(after),
        "mappings": [
            {"path": row.path, "target": row.target, "mode": row.mode}
            for row in sorted(mappings, key=lambda row: row.path)
        ],
        "derived": {entry.target: sorted(entry.files) for entry in derived},
        "add": sorted(changed - before_files.keys()),
        "remove": sorted(changed - after_files.keys()),
        "replace": sorted(changed & before_files.keys() & after_files.keys()),
        "preserve": sorted(after_files.keys() - changed),
    }
    with TemporaryDirectory(prefix=".eutaxis-machine-", dir=output.parent) as temporary:
        staged = Path(temporary) / "candidate"
        staged.mkdir()
        payload = staged / "payload"
        write_payload(payload, after)
        (staged / "review.json").write_bytes(jcs_bytes(review))
        if read_payload(payload) != after:
            raise ValueError("Staged payload differs from the reviewed candidate")
        _atomic_rename_noreplace(staged, output)
    return review


def prepare_machine_release(
    baseline: Path,
    baseline_digest: str,
    bundle: Path,
    capsule: str,
    predecessor: str,
    plan: Path,
    output: Path,
) -> dict[str, object]:
    """Publish a staged payload and deterministic review in an absent directory."""
    output = output.absolute()
    require_output_path(output, baseline, bundle)
    return stage_machine_payload(
        read_payload(baseline),
        baseline_digest,
        read_release(bundle, capsule),
        predecessor,
        read_mappings(plan.absolute()),
        output,
    )


def main(argv: list[str] | None = None) -> int:
    """Prepare a machine payload without applying it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--baseline-digest", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--capsule", required=True)
    parser.add_argument("--predecessor", required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        review = prepare_machine_release(
            args.baseline,
            args.baseline_digest,
            args.bundle,
            args.capsule,
            args.predecessor,
            args.plan,
            args.output,
        )
    except (
        AcquisitionContractError,
        ByteCarrierError,
        DeclarationError,
        FacetRegistryError,
        OSError,
        ValidationError,
        ValueError,
    ) as error:
        parser.exit(1, f"Machine release preparation failed: {error}\n")
    print(review["payload-digest"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
