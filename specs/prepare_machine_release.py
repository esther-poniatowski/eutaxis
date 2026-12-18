"""Compatibility entry point for packaged machine payload staging."""

from eutaxis.releases.prepare_machine_release import (
    DerivedTarget as DerivedTarget,
    Payload as Payload,
    PayloadDirectory as PayloadDirectory,
    PayloadFile as PayloadFile,
    TargetMapping as TargetMapping,
    main as main,
    payload_digest as payload_digest,
    prepare_machine_release as prepare_machine_release,
    read_mappings as read_mappings,
    read_payload as read_payload,
    require_output_path as require_output_path,
    stage_machine_payload as stage_machine_payload,
    write_payload as write_payload,
)

if __name__ == "__main__":
    raise SystemExit(main())
