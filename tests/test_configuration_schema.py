"""Agreement between the configuration schema and the parser of the configuration.

The parser of ``eutaxis.instructions.config`` defines the format
``eutaxis:configuration@2``, and the packaged schema publishes it. Each case below
derives from one branch of the parser and states the verdicts of both.
"""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from eutaxis import data_path
from eutaxis.instructions import ConfigurationError, load_config, models
from eutaxis.instructions.config import CONFIG_SCHEMA, CONFIG_SCHEMA_V1

Document = dict[str, Any]

SCHEMA: Document = json.loads(
    (data_path() / "schemas" / "configuration-v2.schema.json").read_text(
        encoding="utf-8"
    )
)
TEMPLATES = sorted((data_path() / "templates").glob("*/eutaxis.yml"))

SOURCE: Document = {"path": "rules.md"}
DECLARATION: Document = {
    "module": "core",
    "acquisition_manifest": "declarations/acquisition.yaml",
    "acquisition_lock": "declarations/acquisition.lock.json",
    "composition_manifest": "example/core",
    "context": {},
}
AGENT: Document = {"name": "codex", "target": {"path": "AGENTS.md"}}
MODULE: Document = {
    "id": "core",
    "title": "Core",
    "path": "core.md",
    "trigger": "when testing",
    "description": "Core rules.",
}
MEMBER: Document = {"module": "core"}
UNIT: Document = {"name": "batch", "max_bytes": 10, "members": [MEMBER]}
CHAIN: Document = {
    "name": "chain",
    "agent": "codex",
    "sources": ["AGENTS.md"],
    "max_bytes": 10,
}
REFERENCE: Document = {
    "id": "guide",
    "title": "Guide",
    "local_path": "guide.md",
    "github_url": "https://example.org/guide.md",
    "trigger": "when reading",
}


def _without(entry: Document, key: str) -> Document:
    """Return ``entry`` without one key."""
    return {name: value for name, value in entry.items() if name != key}


def _declared(**changes: Any) -> Document:
    """Return a declaration source entry with some fields replaced."""
    return {"declaration": DECLARATION | changes}


def _source(**changes: Any) -> Document:
    """Return the sections that declare one Markdown source."""
    return {"common_sources": [SOURCE | changes]}


def _declaration(**changes: Any) -> Document:
    """Return the sections that declare one declaration source."""
    return {"common_sources": [_declared(**changes)]}


def _agent(**changes: Any) -> Document:
    """Return the sections that declare one agent."""
    return {"agents": [AGENT | changes]}


def _module(**changes: Any) -> Document:
    """Return the sections that declare one task module."""
    return {"task_modules": [MODULE | changes]}


def _units(*units: Any) -> Document:
    """Return the sections that declare loading units of the module ``core``."""
    return {"task_modules": [MODULE], "skill_loading_units": list(units)}


def _unit(**changes: Any) -> Document:
    """Return the sections that declare one loading unit."""
    return _units(UNIT | changes)


def _member(**changes: Any) -> Document:
    """Return the sections that declare one loading unit of one member."""
    return _unit(members=[MEMBER | changes])


def _route(routes: Any, **unit: Any) -> Document:
    """Return the sections that require routes over one loading unit."""
    return _unit(**unit) | {"required_loading_routes": routes}


def _chain(**changes: Any) -> Document:
    """Return the sections that declare one instruction chain."""
    return {"agents": [AGENT], "instruction_chains": [CHAIN | changes]}


def _reference(**changes: Any) -> Document:
    """Return the sections that declare one reference document."""
    return {"reference_docs": [REFERENCE | changes]}


TEXT_KEYS = (
    "task_modules_heading",
    "task_modules_intro",
    "reference_docs_heading",
    "reference_docs_intro",
    "rule_index_heading",
    "rule_index_intro",
    "rule_index_pointer",
)
FLAG_KEYS = ("task_modules_router_enabled", "rule_index_enabled", "strict_rule_labels")
LIMIT_KEYS = ("skill_entrypoint_max_bytes", "max_bytes")
LIST_KEYS = (
    "common_sources",
    "agents",
    "task_modules",
    "skill_loading_units",
    "instruction_chains",
    "reference_docs",
)

ACCEPTED: dict[str, Document] = {
    "format alone": {},
    "unknown key at the root": {"unknown": 1},
    **{f"{key}: text": {key: "Text"} for key in TEXT_KEYS},
    **{f"{key}: false": {key: False} for key in FLAG_KEYS},
    **{f"{key}: integer": {key: 1} for key in LIMIT_KEYS},
    **{f"{key}: null": {key: None} for key in (*LIMIT_KEYS, *LIST_KEYS)},
    **{f"{key}: empty list": {key: []} for key in LIST_KEYS},
    "source: path alone": {"common_sources": ["rules.md"]},
    "source: path key": _source(),
    "source: every key": _source(
        sections=["One"],
        exclude_sections=["Two"],
        heading_offset=1,
        strip_frontmatter=False,
    ),
    "source: one section as text": _source(sections="One", exclude_sections="Two"),
    "source: null sections": _source(sections=None, exclude_sections=None),
    "source: heading_offset zero": _source(heading_offset=0),
    "source: unknown key": _source(unknown=1),
    "declaration": _declaration(),
    "declaration: context values": _declaration(
        context={"a": [1, 1.5, None, {"": True}]}
    ),
    "declaration: segment holding two dots": _declaration(
        acquisition_manifest="a/..b/c.yaml"
    ),
    "agent": _agent(),
    "agent: every key": _agent(
        target={"path": "~/AGENTS.md", "header": "# H", "footer": "F"},
        enabled=False,
        sources=["a.md", SOURCE, _declared()],
        max_bytes=10,
    ),
    "agent: null sources and limit": _agent(sources=None, max_bytes=None),
    "agent: target as text": _agent(target="AGENTS.md"),
    "agent: unknown key": _agent(unknown=1),
    "target: unknown key": _agent(target={"path": "AGENTS.md", "unknown": 1}),
    "task module": _module(),
    "task module: id that is no slug": _module(id="<Module id>"),
    "task module: unknown key": _module(unknown=1),
    "task module: null index source": _module(rule_index_source=None),
    "task module: index source as text": _module(rule_index_source="index.md"),
    "task module: Markdown index source": _module(rule_index_source=SOURCE),
    "task module: declaration sources": _module(
        rule_index_source=_declared(), skill_source=_declared()
    ),
    "loading unit": _unit(),
    "loading unit: unknown key": _unit(unknown=1),
    "loading unit: published": _unit(publish_to="core"),
    "loading unit: null publish_to and includes": _unit(publish_to=None, includes=None),
    "loading unit: includes alone": _units(
        UNIT, {"name": "route", "max_bytes": 20, "includes": ["batch"]}
    ),
    "loading unit: includes as text": _units(
        UNIT, {"name": "route", "max_bytes": 20, "members": [], "includes": "batch"}
    ),
    "member: every key": _member(rules=["one", "two"], include_entrypoint=False),
    "member: rules as text": _member(rules="one"),
    "member: null rules": _member(rules=None),
    "member: unknown key": _member(unknown=1),
    "required routes": _route({"batch": "core"}, publish_to="core"),
    "required routes: empty": _route({}),
    "required routes: null": _route(None),
    "chain": _chain(),
    "chain: unknown key": _chain(unknown=1),
    "reference document": _reference(),
    "reference document: every key": _reference(description="Summary."),
    "reference document: unknown key": _reference(unknown=1),
    "rule_index_target: null": {"rule_index_target": None},
    "rule_index_target: text": {"rule_index_target": "index.md"},
    "rule_index_target: mapping": {
        "rule_index_target": {"path": "index.md", "header": "H", "footer": "F"}
    },
}
"""Configurations that the parser and the schema accept."""

REJECTED: dict[str, tuple[Document, str]] = {
    "retired key root": ({"root": "."}, "retired"),
    **{f"{key}: text": ({key: "yes"}, key) for key in FLAG_KEYS},
    **{f"{key}: null": ({key: None}, key) for key in FLAG_KEYS},
    **{f"{key}: text": ({key: "10"}, key) for key in LIMIT_KEYS},
    **{f"{key}: boolean": ({key: True}, key) for key in LIMIT_KEYS},
    **{f"{key}: zero": ({key: 0}, key) for key in LIMIT_KEYS},
    **{f"{key}: mapping": ({key: {}}, "must be a list") for key in LIST_KEYS},
    "source: integer": ({"common_sources": [3]}, "Invalid source"),
    "source: null": ({"common_sources": [None]}, "Invalid source"),
    "source: no path": ({"common_sources": [{"sections": ["One"]}]}, "'path'"),
    "source: sections mapping": (_source(sections={"a": 1}), "list of strings"),
    "source: exclude_sections integer": (
        _source(exclude_sections=3),
        "list of strings",
    ),
    "source: heading_offset text": (_source(heading_offset="1"), "heading_offset"),
    "source: heading_offset null": (_source(heading_offset=None), "heading_offset"),
    "source: heading_offset negative": (_source(heading_offset=-1), "non-negative"),
    "source: strip_frontmatter text": (
        _source(strip_frontmatter="no"),
        "strip_frontmatter",
    ),
    "declaration: key beside it": (
        {"common_sources": [_declared() | SOURCE]},
        "admits only",
    ),
    "declaration: text": ({"common_sources": [{"declaration": "a"}]}, "a mapping"),
    "declaration: unknown key": (_declaration(unknown=1), "unknown fields"),
    **{
        f"declaration: no {key}": (
            {"common_sources": [{"declaration": _without(DECLARATION, key)}]},
            f"is missing: {key}",
        )
        for key in DECLARATION
    },
    **{
        f"declaration: {key} integer": (_declaration(**{key: 3}), key)
        for key in DECLARATION
    },
    **{
        f"declaration: {key} blank": (_declaration(**{key: " "}), "non-empty")
        for key in _without(DECLARATION, "context")
    },
    **{
        f"declaration: {key} {path}": (_declaration(**{key: path}), "command root")
        for key in ("acquisition_manifest", "acquisition_lock")
        for path in ("/a.yaml", "../a.yaml", "a/../b.yaml", "a/..")
    },
    "declaration: empty context key": (
        _declaration(context={"": 1}),
        "non-empty string keys",
    ),
    "declaration: integer context key": (
        _declaration(context={1: 1}),
        "non-empty string keys",
    ),
    "agent: text": ({"agents": ["codex"]}, "Invalid agent"),
    "agent: no name": ({"agents": [_without(AGENT, "name")]}, "'name'"),
    "agent: no target": ({"agents": [_without(AGENT, "target")]}, "'target'"),
    "agent: enabled text": (_agent(enabled="yes"), "enabled"),
    "agent: sources text": (_agent(sources="a.md"), "must be a list"),
    "agent: max_bytes zero": (_agent(max_bytes=0), "max_bytes"),
    "agent: max_bytes text": (_agent(max_bytes="10"), "max_bytes"),
    "target: null": (_agent(target=None), "Invalid target"),
    "target: list": (_agent(target=["AGENTS.md"]), "Invalid target"),
    "target: no path": (_agent(target={"header": "H"}), "'path'"),
    "rule_index_target: integer": ({"rule_index_target": 3}, "Invalid target"),
    "rule_index_target: no path": ({"rule_index_target": {}}, "'path'"),
    "task module: text": ({"task_modules": ["core.md"]}, "Invalid task_module"),
    **{
        f"task module: no {key}": ({"task_modules": [_without(MODULE, key)]}, key)
        for key in ("id", "title", "path", "trigger")
    },
    "task module: index source integer": (
        _module(rule_index_source=3),
        "Invalid source",
    ),
    "task module: index source without path": (
        _module(rule_index_source={}),
        "'path'",
    ),
    "task module: null skill source": (_module(skill_source=None), "Invalid source"),
    "task module: empty skill source": (_module(skill_source={}), "'path'"),
    "task module: skill source as text": (
        _module(skill_source="core.md"),
        "must be a declaration source",
    ),
    "task module: Markdown skill source": (
        _module(skill_source=SOURCE),
        "must be a declaration source",
    ),
    "loading unit: text": (_units("batch"), "Invalid skill loading unit"),
    "loading unit: no name": (_units(_without(UNIT, "name")), "'name'"),
    "loading unit: no max_bytes": (_units(_without(UNIT, "max_bytes")), "'max_bytes'"),
    "loading unit: null max_bytes": (_unit(max_bytes=None), "max_bytes"),
    "loading unit: zero max_bytes": (_unit(max_bytes=0), "max_bytes"),
    "loading unit: upper-case name": (_unit(name="Batch"), "safe lowercase slug"),
    "loading unit: name ending in a newline": (
        _unit(name="batch\n"),
        "safe lowercase slug",
    ),
    "loading unit: no member and no include": (
        _units(_without(UNIT, "members")),
        "members or includes",
    ),
    "loading unit: empty members and includes": (
        _unit(members=[], includes=[]),
        "members or includes",
    ),
    "loading unit: null includes alone": (
        _units(_without(UNIT, "members") | {"includes": None}),
        "members or includes",
    ),
    "loading unit: null members": (_unit(members=None), "must be a list"),
    "loading unit: repeated include": (
        _units(UNIT, UNIT | {"name": "route", "includes": ["batch", "batch"]}),
        "more than once",
    ),
    "loading unit: includes mapping": (_unit(includes={"a": 1}), "list of strings"),
    "member: text": (_unit(members=["core"]), "'module' key"),
    "member: no module": (_unit(members=[{"rules": ["one"]}]), "'module' key"),
    "member: repeated rule": (_member(rules=["one", "one"]), "more than once"),
    "member: rules integer": (_member(rules=3), "list of strings"),
    "member: include_entrypoint text": (
        _member(include_entrypoint="no"),
        "include_entrypoint",
    ),
    "required routes: list": (_route(["batch"]), "must be a mapping"),
    "required routes: upper-case name": (_route({"Batch": "core"}), "route name"),
    "required routes: integer name": (_route({1: "core"}), "route name"),
    "required routes: upper-case owner": (_route({"batch": "Core"}), "route owner"),
    "required routes: null owner": (_route({"batch": None}), "route owner"),
    "chain: text": (
        {"agents": [AGENT], "instruction_chains": ["chain"]},
        "Invalid instruction chain",
    ),
    **{
        f"chain: no {key}": (
            {"agents": [AGENT], "instruction_chains": [_without(CHAIN, key)]},
            f"'{key}'",
        )
        for key in CHAIN
    },
    "chain: sources text": (_chain(sources="AGENTS.md"), "must declare sources"),
    "chain: empty sources": (_chain(sources=[]), "must declare sources"),
    "chain: null max_bytes": (_chain(max_bytes=None), "max_bytes"),
    "chain: boolean max_bytes": (_chain(max_bytes=True), "max_bytes"),
    "reference document: text": (
        {"reference_docs": ["guide.md"]},
        "Invalid reference_doc",
    ),
    **{
        f"reference document: no {key}": (
            {"reference_docs": [_without(REFERENCE, key)]},
            f"'{key}'",
        )
        for key in REFERENCE
    },
}
"""Configurations that both reject, each with the message of the parser."""

OTHER = DECLARATION | {"module": "other", "composition_manifest": "example/other"}
ROUTE: Document = {"name": "route", "max_bytes": 20, "includes": ["batch"]}

PARSER_ONLY: dict[str, tuple[Document, str]] = {
    # Uniqueness of one field among the entries of a list.
    "two agents with one name": ({"agents": [AGENT, AGENT]}, "Duplicate agent"),
    "two task modules with one id": (
        {"task_modules": [MODULE, MODULE | {"title": "Other"}]},
        "Duplicate task_module",
    ),
    "two loading units with one name": (_units(UNIT, UNIT), "Duplicate skill loading"),
    "two members with one module": (
        _unit(members=[MEMBER, MEMBER | {"rules": ["one"]}]),
        "more than once",
    ),
    "two chains with one name": (
        {"agents": [AGENT], "instruction_chains": [CHAIN, CHAIN]},
        "Duplicate instruction chain",
    ),
    "two reference documents with one id": (
        {"reference_docs": [REFERENCE, REFERENCE]},
        "Duplicate reference_doc",
    ),
    # Agreement between two values of the file.
    "index declaration of another module": (
        _module(rule_index_source=_declared(module="other")),
        "must use the task module id",
    ),
    "skill declaration of another module": (
        _module(skill_source=_declared(module="other")),
        "must use the task module id",
    ),
    "one composition manifest with two inputs": (
        {"common_sources": [_declared(), _declared(module="other")]},
        "different source inputs",
    ),
    "one declaration module with two inputs": (
        {"common_sources": [_declared(), {"declaration": OTHER | {"module": "core"}}]},
        "ambiguous",
    ),
    # References to another entry of the file.
    "chain of an unknown agent": (_chain(agent="missing"), "unknown agent"),
    "member of an unknown module": (_member(module="missing"), "unknown task modules"),
    "unknown included unit": (_unit(includes=["missing"]), "includes unknown"),
    "cycle of loading units": (
        _units(UNIT | {"includes": ["route"]}, ROUTE),
        "form a cycle",
    ),
    "publication to an unknown module": (
        _unit(publish_to="missing"),
        "unknown task module",
    ),
    "publication without the entrypoint of its owner": (
        _unit(publish_to="core", members=[MEMBER | {"include_entrypoint": False}]),
        "must include the entrypoint",
    ),
    "required route that no unit declares": (
        _route({"missing": "core"}),
        "is not declared",
    ),
    "required route that is not published": (
        _route({"batch": "core"}),
        "must publish to",
    ),
    "required route published to another owner": (
        _route({"batch": "other"}, publish_to="core"),
        "must publish to",
    ),
    # Content of another file.
    "task module described nowhere": (
        {"task_modules": [_without(MODULE, "description")]},
        "has no description",
    ),
    "task module with a null description": (
        _module(description=None),
        "has no description",
    ),
    # Values that the data model of JSON does not distinguish or does not hold.
    "max_bytes: integral float": ({"max_bytes": 1.0}, "max_bytes"),
    "heading_offset: integral float": (_source(heading_offset=1.0), "heading_offset"),
    "context: not-a-number": (
        _declaration(context={"a": float("nan")}),
        "only JSON values",
    ),
    "context: nested integer key": (
        _declaration(context={"a": {1: 1}}),
        "only JSON values",
    ),
}
"""Configurations that the parser rejects by a constraint that the schema does not state."""

NUMBERED: Document = {"task_modules": [MODULE | {"id": "3"}]}

CONVERTED: dict[str, Document] = {
    **{f"{key}: integer": {key: 3} for key in TEXT_KEYS},
    "source: path integer": _source(path=3),
    "source: integer section": _source(sections=[3]),
    "source: boolean heading_offset": _source(heading_offset=True),
    "agent: name integer": _agent(name=3),
    "target: path integer": _agent(target={"path": 3}),
    "target: null header": _agent(target={"path": "AGENTS.md", "header": None}),
    "target: null footer": _agent(target={"path": "AGENTS.md", "footer": None}),
    **{f"task module: {key} integer": _module(**{key: 3}) for key in MODULE},
    "task module: title list": _module(title=["Core"]),
    "loading unit: publish_to integer": NUMBERED
    | {"skill_loading_units": [UNIT | {"members": [{"module": "3"}], "publish_to": 3}]},
    "member: module integer": NUMBERED
    | {"skill_loading_units": [UNIT | {"members": [{"module": 3}]}]},
    "chain: name integer": _chain(name=3),
    "chain: agent integer": {
        "agents": [AGENT | {"name": "3"}],
        "instruction_chains": [CHAIN | {"agent": 3}],
    },
    "chain: integer source": _chain(sources=[3]),
    **{
        f"reference document: {key} integer": _reference(**{key: 3})
        for key in (*REFERENCE, "description")
    },
}
"""Configurations that the parser reads by converting a value of another type.

The guide and the models declare the type of each value, and the schema states that type.
"""


def _parser_error(path: Path) -> str | None:
    """Return the message by which the parser rejects a file, if it does."""
    try:
        load_config(path)
    except ConfigurationError as exc:
        return str(exc)
    return None


def _schema_accepts(path: Path) -> bool:
    """Return whether the schema accepts a file."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    return bool(Draft202012Validator(SCHEMA).is_valid(document))


def _write(tmp_path: Path, document: object) -> Path:
    """Write one configuration file."""
    path = tmp_path / "eutaxis.yml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


def _configuration(sections: Document) -> Document:
    """Return a configuration of the current format that holds ``sections``."""
    return {"_schema": CONFIG_SCHEMA} | sections


def test_schema_is_valid_and_names_the_current_format() -> None:
    Draft202012Validator.check_schema(SCHEMA)

    assert SCHEMA["properties"]["_schema"]["const"] == CONFIG_SCHEMA


@pytest.mark.parametrize("sections", ACCEPTED.values(), ids=ACCEPTED)
def test_parser_and_schema_accept(tmp_path: Path, sections: Document) -> None:
    path = _write(tmp_path, _configuration(sections))

    assert _parser_error(path) is None
    assert _schema_accepts(path)


@pytest.mark.parametrize(("sections", "message"), REJECTED.values(), ids=REJECTED)
def test_parser_and_schema_reject(
    tmp_path: Path, sections: Document, message: str
) -> None:
    path = _write(tmp_path, _configuration(sections))

    assert message in (_parser_error(path) or "")
    assert not _schema_accepts(path)


@pytest.mark.parametrize(
    "document",
    [
        None,
        ["_schema"],
        "text",
        {"agents": []},
        {"_schema": None},
        {"_schema": "eutaxis:configuration@3"},
    ],
    ids=["empty", "list", "text", "no format", "null format", "unknown format"],
)
def test_parser_and_schema_reject_the_envelope(
    tmp_path: Path, document: object
) -> None:
    path = _write(tmp_path, document)

    assert _parser_error(path) is not None
    assert not _schema_accepts(path)


@pytest.mark.parametrize(("sections", "message"), PARSER_ONLY.values(), ids=PARSER_ONLY)
def test_parser_alone_rejects(tmp_path: Path, sections: Document, message: str) -> None:
    path = _write(tmp_path, _configuration(sections))

    assert message in (_parser_error(path) or "")
    assert _schema_accepts(path)


@pytest.mark.parametrize("sections", CONVERTED.values(), ids=CONVERTED)
def test_schema_rejects_values_that_the_parser_converts(
    tmp_path: Path, sections: Document
) -> None:
    path = _write(tmp_path, _configuration(sections))

    assert _parser_error(path) is None
    assert not _schema_accepts(path)


def test_schema_rejects_the_legacy_format_that_the_parser_reads(tmp_path: Path) -> None:
    path = _write(tmp_path, {"_schema": CONFIG_SCHEMA_V1} | _agent())

    assert _parser_error(path) is None
    assert not _schema_accepts(path)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.parent.name)
def test_parser_and_schema_accept_each_packaged_template(template: Path) -> None:
    assert _parser_error(template) is None
    assert _schema_accepts(template)


def test_schema_lists_every_key_of_the_models() -> None:
    entries = {
        "markdown-source": models.SourceFile,
        "declaration-source": models.DeclarationSource,
        "task-module": models.TaskModule,
        "skill-loading-unit": models.SkillLoadingUnit,
        "skill-loading-member": models.SkillLoadingMember,
        "instruction-chain": models.InstructionChain,
        "reference-doc": models.ReferenceDoc,
        "agent": models.AgentConfig,
        "target": models.TargetConfig,
    }
    for name, model in entries.items():
        assert set(SCHEMA["$defs"][name]["properties"]) == {
            field.name for field in fields(model)
        }, name

    # The loader computes the paths, and the key max_bytes fills default_max_bytes.
    computed = {"root", "config_path", "default_max_bytes"}
    keys = {field.name for field in fields(models.InstructionConfig)} - computed
    assert set(SCHEMA["properties"]) == keys | {"_schema", "root", "max_bytes"}
