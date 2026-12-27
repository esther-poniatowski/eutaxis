"""Exceptions for the commands subsystem."""

from __future__ import annotations

from ..skill_placement import SkillPlacementError


class CommandError(Exception):
    """Base exception for the commands subsystem.

    The exit status follows the command-line conventions: 2 for an error
    that prevents the command from running as asked (an unknown name, an
    invalid source or state file, a target that requires ``--force``), and
    1 for a source that a validation gate rejects.
    """

    exit_code = 2


class CommandNotFoundError(CommandError):
    """Raised when a referenced command name is unknown."""


class CommandRenderError(CommandError):
    """Raised when a command source cannot be parsed or rendered."""


class TemplateError(CommandError):
    """Raised when a template references an unknown variable or is malformed."""


class OwnershipError(CommandError):
    """Raised when an install/uninstall target is not eutaxis-owned."""

    exit_code = 2


class FailureModeError(CommandError, SkillPlacementError):
    """Raised when a source's failure-mode classification forbids the target regime.

    A ``failure-mode: silent`` source cannot ship as a ``model-invoked`` skill;
    the model-judgment activation gate gives no visibility guarantee before the
    first irreversible action. A ``silent`` source with
    ``required-visibility: pre-invocation`` cannot ship as a ``user-invoked``
    skill either; it routes only to the always-on body. A ``silent`` source
    that declares ``model-activation-reason`` may ship as a skill that admits
    model invocation. See the ``failure-mode-as-source-field`` and
    ``model-activation-of-silent-sources`` ADRs.
    """

    exit_code = 1
