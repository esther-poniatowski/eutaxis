"""Compatibility entry point for the packaged capsule verifier."""

from eutaxis.releases.verify_release_capsule import (
    ACQUISITION_FIELDS as ACQUISITION_FIELDS,
    main as main,
    verify_bundle as verify_bundle,
    verify_capsule as verify_capsule,
)

if __name__ == "__main__":
    raise SystemExit(main())
