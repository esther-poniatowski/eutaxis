"""Read reviewed release artifacts from stable local snapshots."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from eutaxis.declarations.byte_carriers import _trusted_directory_from_workspace_path

from .verify_release_capsule import (
    _load_record,
    _object,
    _open_bundle_blobs,
    _read,
    verify_capsule,
)


@dataclass(frozen=True)
class Release:
    """Bundle bytes checked against the selected capsule."""

    address: str
    predecessor: str | None
    baseline: Mapping[str, bytes | None]
    targets: Mapping[str, bytes | None]
    blobs: tuple[bytes, ...]
    distribution: str | None = None
    workspace: Mapping[str, str] | None = None


def read_release(bundle: Path, address: str) -> Release:
    """Verify one capsule and retain its exact artifacts and reachable history."""
    with _open_bundle_blobs(bundle) as blobs:
        verify_capsule(blobs, address)
        capsule = _load_record(blobs, address, "release")
        review = _load_record(blobs, capsule["review-packet"], "review")
        baseline = _object(_read(blobs, review["artifacts"]["baseline"]))
        before, after = (
            {
                name: None if digest is None else _read(blobs, digest)
                for name, digest in entries.items()
            }
            for entries in (baseline, capsule["managed-targets"])
        )
        blobs.verify()
        workspace = dict(capsule["workspace-files"])
        for field in ("acquisition-manifest", "acquisition-lock"):
            reference = capsule[field]
            workspace[reference["path"]] = reference["sha256"]
        return Release(
            address,
            capsule["predecessor"],
            MappingProxyType(before),
            MappingProxyType(after),
            tuple(blobs.observed_bytes()),
            capsule["distribution-revision"],
            MappingProxyType(workspace),
        )


def digest_name(value: object) -> str:
    """Return the filename component of a SHA-256 address."""
    if not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError(f"Invalid release store digest: {value!r}")
    return value.removeprefix("sha256:")


def read_file(path: Path) -> bytes | None:
    """Read a stable regular file, preserving the distinction from absence."""
    with _trusted_directory_from_workspace_path(str(path.parent)) as root:
        with root.retain_directory(".") as directory:
            observed = directory.read_optional_authoritative(path.name)
            if observed is None:
                return None
            directory.verify(observed)
            return observed.data
