"""The catalogue of the rules of ``eutaxis declarations check``.

A rule names one class of defect of a declaration corpus. The driver name and the identifier of
the rule are the first two components of the identity of a finding, so neither depends on the
wording of a message. The level of a rule is its default level, and the level of each of its
results. The check stops at its first defect, and every defect fails the check, so every rule has
level ``error``.

Each rule reports one class of failure. A failure of no class of the catalogue, such as an
unreadable source, is an operational failure of the check: it is no defect of the corpus, and the
log reports it as the reason why the run failed, never as a result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .exceptions import (
    AcquisitionContractError,
    DeclarationRegistryError,
    DeclarationSchemaError,
    DeclarationSemanticError,
    FacetRegistryError,
    FacetRegistrySchemaError,
    FacetRegistrySemanticError,
)

TOOL_NAME = "eutaxis"
"""Driver name of the log, the first component of the identity of each finding."""


@dataclass(frozen=True)
class Rule:
    """One class of defect, with its stable identifier, its description and its level."""

    id: str
    description: str
    level: Literal["error", "warning", "note"] = "error"


DECLARATION_SCHEMA = Rule(
    "declaration/schema", "A declaration violates the schema of its kind."
)
DECLARATION_SEMANTIC = Rule(
    "declaration/semantic",
    "A declaration violates an invariant that relates several of its fields.",
)
DECLARATION_REGISTRY = Rule(
    "declaration/registry",
    "A declaration violates a contract between the records of the corpus.",
)
FACET_REGISTRY_SCHEMA = Rule(
    "facet-registry/schema", "A context-facet registry violates its schema."
)
FACET_REGISTRY_SEMANTIC = Rule(
    "facet-registry/semantic",
    "A context-facet registry violates an invariant that relates several of its fields.",
)
FACET_CONTEXT = Rule(
    "facet/context",
    "A context facet is unknown, or holds a value that its registry rejects.",
)
ACQUISITION_CONTRACT = Rule(
    "acquisition/contract",
    "The acquisition manifest, or a source that it names, violates the acquisition contract.",
)

RULES: tuple[Rule, ...] = (
    DECLARATION_SCHEMA,
    DECLARATION_SEMANTIC,
    DECLARATION_REGISTRY,
    FACET_REGISTRY_SCHEMA,
    FACET_REGISTRY_SEMANTIC,
    FACET_CONTEXT,
    ACQUISITION_CONTRACT,
)
"""Every rule that the check can emit, in the order of the driver of the log."""

_RULE_OF_CLASS: tuple[tuple[type[Exception], Rule], ...] = (
    (DeclarationSchemaError, DECLARATION_SCHEMA),
    (DeclarationSemanticError, DECLARATION_SEMANTIC),
    (DeclarationRegistryError, DECLARATION_REGISTRY),
    (FacetRegistrySchemaError, FACET_REGISTRY_SCHEMA),
    (FacetRegistrySemanticError, FACET_REGISTRY_SEMANTIC),
    (FacetRegistryError, FACET_CONTEXT),
    (AcquisitionContractError, ACQUISITION_CONTRACT),
)
"""The rule of each class of defect; a subclass precedes the class that it refines."""

DEFECTS: tuple[type[Exception], ...] = tuple(error for error, _ in _RULE_OF_CLASS)
"""The classes of failure that the check reports as defects of the corpus."""


def rule_of(defect: BaseException) -> Rule:
    """Return the rule of ``defect``, the first rule whose class ``defect`` belongs to.

    Raises
    ------
    TypeError
        If ``defect`` belongs to no class of the catalogue.
    """
    for error_class, rule in _RULE_OF_CLASS:
        if isinstance(defect, error_class):
            return rule
    raise TypeError(f"{type(defect).__name__} is no defect of the catalogue")
