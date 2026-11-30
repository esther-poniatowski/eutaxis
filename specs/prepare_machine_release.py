"""Stage verified successor files against a reviewed machine payload."""

from __future__ import annotations

import argparse
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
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

from .release_activation_store import TargetBytes, digest_name, read_file, read_release
from .verify_release_capsule import _digest


@dataclass(frozen=True)
class PayloadFile:
    """Capture one payload file's bytes and permission bits."""

    content: bytes
    mode: int

    def record(self) -> dict[str, str | int]:
        """Return the file attributes bound by the review."""
        return {"sha256": _digest(self.content), "mode": self.mode}


@dataclass(frozen=True)
class TargetMapping:
    """Bind a portable file coordinate to a machine payload path."""

    target: str
    path: str
    mode: int | None = None


def _walk_error(error: OSError) -> None:
    """Propagate filesystem errors while enumerating the baseline."""
    raise error


def _file_paths(root: Path) -> set[str]:
    """Find regular file coordinates without following symbolic links."""
    paths: set[str] = set()
    for directory, subdirs, files in os.walk(root, onerror=_walk_error):
        for name in subdirs:
            if not stat.S_ISDIR((Path(directory) / name).lstat().st_mode):
                raise ValueError(f"Expected a regular payload directory: {name!r}")
        for name in files:
            relative = (Path(directory) / name).relative_to(root).as_posix()
            paths.add(normalized_relative_path(relative, allow_dot=False))
    return paths


def read_payload(root: Path) -> dict[str, PayloadFile]:
    """Read a regular-file payload through a retained directory."""
    root = root.absolute()
    with _trusted_directory_from_workspace_path(str(root)) as workspace:
        with workspace.retain_directory(".") as directory:
            paths = _file_paths(root)
            observations = [
                directory.read_authoritative(name) for name in sorted(paths)
            ]
            for observation in observations:
                directory.verify(observation)
            if _file_paths(root) != paths:
                raise ValueError("Payload file set changed during preparation")
            return {
                item.path: PayloadFile(item.data, stat.S_IMODE(item.before.mode))
                for item in observations
            }


def payload_digest(payload: dict[str, PayloadFile]) -> str:
    """Bind all payload paths, bytes and permission bits."""
    return _digest(jcs_bytes({name: entry.record() for name, entry in payload.items()}))


def _validate_paths(paths: set[str]) -> None:
    """Reject file overlaps and case- or normalization-equivalent components."""
    spellings: dict[str, str] = {}
    file_identities = {normalize("NFD", path).casefold() for path in paths}
    for path in sorted(paths):
        for item in (PurePosixPath(path), *PurePosixPath(path).parents[:-1]):
            name = item.as_posix()
            identity = normalize("NFD", name).casefold()
            if spellings.setdefault(identity, name) != name:
                raise ValueError(f"Payload path spellings collide: {name!r}")
            if name != path and identity in file_identities:
                raise ValueError(f"Payload path requires a file as a parent: {name!r}")


def _read_mappings(plan: Path) -> tuple[TargetMapping, ...]:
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
    baseline: dict[str, PayloadFile],
    portable_before: TargetBytes,
    portable_after: TargetBytes,
    mappings: tuple[TargetMapping, ...],
) -> dict[str, PayloadFile]:
    """Overlay explicitly mapped changes onto the complete machine baseline."""
    by_path = {row.path: row for row in mappings}
    if len(by_path) != len(mappings):
        raise ValueError("Multiple mappings write the same payload path")
    changed_targets = {
        name
        for name in portable_before.keys() | portable_after.keys()
        if portable_before.get(name) != portable_after.get(name)
    }
    if missing := changed_targets - {row.target for row in mappings}:
        raise ValueError(f"Changed portable targets lack a mapping: {sorted(missing)}")
    _validate_paths(set(baseline) | set(by_path))
    candidate = baseline.copy()
    for path, row in by_path.items():
        if row.target not in portable_after:
            raise ValueError(f"Unknown portable target: {row.target!r}")
        previous = baseline.get(path)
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
    return candidate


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
    digest_name(baseline_digest)
    digest_name(predecessor)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output already exists: {output}")
    destination = PurePosixPath(normalize("NFD", str(output.resolve())).casefold())
    for input_root in (baseline, bundle):
        input_path = PurePosixPath(
            normalize("NFD", str(input_root.resolve())).casefold()
        )
        if destination.is_relative_to(input_path):
            raise ValueError("Output must be outside each input tree")
    successor = read_release(bundle, capsule)
    if successor.predecessor != predecessor:
        raise ValueError("Capsule does not name the expected predecessor")
    before = read_payload(baseline)
    if payload_digest(before) != baseline_digest:
        raise ValueError(
            "Machine baseline payload digest differs from the reviewed digest"
        )
    mappings = _read_mappings(plan.absolute())
    after = _candidate_payload(before, successor.baseline, successor.targets, mappings)
    changed = {
        name
        for name in before.keys() | after.keys()
        if before.get(name) != after.get(name)
    }
    review: dict[str, object] = {
        "capsule": capsule,
        "predecessor": predecessor,
        "baseline-digest": baseline_digest,
        "payload-digest": payload_digest(after),
        "mappings": [
            {"path": row.path, "target": row.target, "mode": row.mode}
            for row in sorted(mappings, key=lambda row: row.path)
        ],
        "add": sorted(changed - before.keys()),
        "remove": sorted(changed - after.keys()),
        "replace": sorted(changed & before.keys() & after.keys()),
        "preserve": sorted(after.keys() - changed),
    }
    with TemporaryDirectory(prefix=".eutaxis-machine-", dir=output.parent) as temporary:
        staged = Path(temporary) / "candidate"
        payload = staged / "payload"
        payload.mkdir(parents=True)
        for name, entry in after.items():
            target = payload / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(entry.content)
            target.chmod(entry.mode)
        (staged / "review.json").write_bytes(jcs_bytes(review))
        if read_payload(payload) != after:
            raise ValueError("Staged payload differs from the reviewed candidate")
        if (
            read_payload(baseline) != before
            or _read_mappings(plan.absolute()) != mappings
        ):
            raise ValueError("Machine release inputs changed during preparation")
        _atomic_rename_noreplace(staged, output)
    return review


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
