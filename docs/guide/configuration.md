---
tags: []
aliases:
  - Configuration
index: ""
---

# Configuration

Shared sources, per-agent sources, and output targets are declared in a YAML configuration file, read by the `generate` command. The configuration file is named `eutaxis.yml` and lies at one of the places searched by [Hodegos](https://github.com/esther-poniatowski/hodegos/blob/main/docs/specification.md): the project root, its subfolder `.config/`, or its subfolder `config/`. A file kept in another folder, such as `shared/`, must be named with the configuration option `--config`. Relative paths written in the file resolve against the root of the command, never against the folder of the file, so the file can move between these places without an edit. The resolution of the root and the lookup of the file are stated in [Root and configuration file](cli-reference.md#root-and-configuration-file).

## Top-level keys

```yaml
_schema: eutaxis:configuration@2 # required; the format of the file
common_sources:                  # source entries shared across all agents
task_modules:                    # source entries compiled to Skill artifacts
task_modules_router_enabled:     # default true; set false to suppress the pointer section
skill_entrypoint_max_bytes:      # optional byte limit checked by `skills budget`
skill_loading_units:             # finite task-specific Skill reads and their limits
required_loading_routes:         # routes that must be published to named Skill owners
instruction_chains:              # generated targets plus project instruction files
strict_rule_labels:              # default false; set true to fail generate and check on a rejected label line
agents:                          # cumulative-file targets
```

The key `_schema` is required, and every other key is optional. An empty `common_sources` list (or omitted key) means no shared content. With an empty `agents` list, no cumulative file is produced. Absolute target paths and paths beginning with `~` can target files outside the root, such as `~/.codex/AGENTS.md`.

The cumulative-file surface (`eutaxis generate`) is fed by the list `common_sources`. The on-demand Skill surface (`eutaxis skills install`) is fed by the list `task_modules`. The two lists are independent. See [Concepts: two compilation surfaces](concepts.md) for the mental model.

## Format identifier

The format of the file is declared by the key `_schema`. The current value is `eutaxis:configuration@2`. Version 1 configurations, whose sources are Markdown files only, are still read by Eutaxis. A declaration source requires version 2. Therefore, the whole version 2 file is rejected by an older Eutaxis reader, so no structured source is silently ignored. A missing or unsupported identifier is a configuration error, and the message names version 2 as the current value.

The contract `eutaxis:configuration@2` is published as the JSON Schema [`configuration.v2.schema.json`](../../src/eutaxis/data/schemas/configuration.v2.schema.json), with which a consumer can validate its `eutaxis.yml`. To migrate a version 1 file to version 2, set the value of `_schema` to `eutaxis:configuration@2`. Every other key keeps its form and its meaning.

## Source entries

Each entry in `common_sources` or an agent's `sources` list has the form:

```yaml
- path: <relative-path-to-markdown-file>
  sections:            # optional
    - "Heading text"
    - "Another heading"
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `path` | string | yes | Path to a markdown source file, relative to the configured root. |
| `sections` | list of strings | no | Heading titles to extract. When omitted, the full file content is included. |
| `exclude_sections` | list of strings | no | Heading titles to remove. Removed sections include nested subsections. |
| `heading_offset` | integer | no | Number of levels to add to all headings in this source. |
| `strip_frontmatter` | bool | no | Strip top-level YAML frontmatter before assembly. Defaults to `true`. |

When `sections` is present, extraction is limited to the content under headings whose text matches exactly. Each extracted block runs from its heading to the next heading at the same or higher level. YAML frontmatter (`---` fences at the top of a file) is stripped before extraction.

Missing source files abort generation. This prevents stale generated instruction files from silently omitting required modules.

In version 2, a declaration source is also admitted at any position where a Markdown source is admitted:

```yaml
common_sources:
  - declaration:
      module: process-core
      acquisition_manifest: declarations/acquisition.yaml
      acquisition_lock: declarations/acquisition.lock.json
      composition_manifest: example/global-instructions
      context:
        artifact.is-created-or-revised: true
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `module` | non-empty string | yes | Stable module name used by the rule index and plan report. |
| `acquisition_manifest` | root-relative path | yes | Acquisition manifest for the locked corpus. |
| `acquisition_lock` | root-relative path | yes | Lock matched to the acquisition manifest. |
| `composition_manifest` | non-empty string | yes | Composition manifest resolved for this source. |
| `context` | mapping of JSON values | yes | Complete typed applicability context supplied to semantic resolution. |

The declaration source resolves and renders once per command. Its immutable candidate bytes then occupy that exact position in every applicable generated output. Plan and check use the same candidate for their content comparison and selection report. The report includes the candidate digest and the ordered final-effective record identifiers. Every declaration that contributes to the candidate bytes, including a rule-set frame rendered around its effective members, is exposed separately by the Python facade. A valid source with no effective records is reported explicitly. Excluded, inapplicable and inactive candidates remain available through `declarations explain`; they are not selected records in the artifact facade.

## Task module entries

Each entry in `task_modules` selects the source of a Skill artifact. Markdown is the default source:

```yaml
task_modules:
  - id: prose-writing-style
    title: Prose writing style
    path: docs/instructions/tasks/prose-writing-style.md
    trigger: when drafting or revising documentation, articles, or long-form prose
    description: How to write expository prose.   # optional; falls back to frontmatter
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `id` | string | yes | Unique slug identifying the rule set. Used by `eutaxis skills` commands. |
| `title` | string | yes | Human-readable title used in the pointer section when emitted. |
| `path` | string | yes | Module path relative to the configured root. Also supplies the Markdown source by default. |
| `trigger` | string | yes | Plain-language activation hint, surfaced in the pointer section when emitted. |
| `description` | string | no | One-line summary. When omitted, the loader reads it from the source file's YAML frontmatter. |
| `rule_index_source` | source entry | no | Source used for this module's standalone rule-index row. Defaults to `path`. |
| `skill_source` | declaration source entry | no | Authenticated rule-set source for the installed Skill and its loading units. Defaults to `path`. |

Markdown Skill sources require `name`, `description`, `invocation` and `failure-mode` in their frontmatter. Silent sources also require `required-visibility`. A silent source may declare `model-activation-reason` to ship in a Skill whose `invocation` includes `model`. These fields are checked by the compiler against the [source schema](concepts.md).

The optional field `rule_index_source` accepts the same Markdown or declaration source grammar as the `common_sources` list. When this field holds a declaration source, its `module` must equal the task module `id`. In the example, the Markdown file remains the Skill source, while the index labels of the module are supplied by an authenticated manifest:

```yaml
_schema: eutaxis:configuration@2
task_modules:
  - id: testing
    title: Testing
    path: docs/instructions/tasks/testing.md
    trigger: when changing tested behavior
    rule_index_source:
      declaration:
        module: testing
        acquisition_manifest: declarations/acquisition.yaml
        acquisition_lock: declarations/acquisition.lock.json
        composition_manifest: example/testing-skill
        context:
          example.repository: true
```

Under configuration schema 2, `skill_source` can select a separate-directory manifest that names one rule set. The declaration's module and the manifest's target must both match the task module's `id`. The Skill metadata are read from the structured records.

```yaml
_schema: eutaxis:configuration@2
task_modules:
  - id: python
    title: Python
    path: docs/instructions/tasks/python.md
    trigger: when authoring Python source
    description: Python authoring guidance
    skill_source:
      declaration:
        module: python
        acquisition_manifest: declarations/acquisition.yaml
        acquisition_lock: declarations/acquisition.lock.json
        composition_manifest: example/python-skill
        context: {}
```

Loading routes are built from the installed Skill render, and those files are measured by the budget checks. A structured rule-set Skill can be included in a loading unit through its entrypoint. Markdown is preserved in the structured render. Write relative links from the installed entrypoint. By default, `description` is read by the task router from `path`. Set `description` if that Markdown file is absent. Set `rule_index_source` to select a structured source for the rule index and configured rule queries.

Each `task_modules` entry is listed in a pointer section of the default cumulative file. When the rule sets are also compiled to Skills via `eutaxis skills install`, the pointer section is redundant; to suppress it, set `task_modules_router_enabled: false` at the top level of the configuration.

## Skill loading budgets ^skill-loading-budgets

The size of each rendered `SKILL.md` is checked by the command `eutaxis skills budget` against the configuration key `skill_entrypoint_max_bytes`. The exact entrypoints and rule files for one task are listed in a declared loading unit:

```yaml
skill_entrypoint_max_bytes: 16384
skill_loading_units:
  - name: prose-batch
    max_bytes: 40000
    members:
      - module: prose-authoring-workflow
        rules:
          - prose-section-tier
          - prose-reading-pass
      - module: prose-writing-style
        include_entrypoint: false
        rules:
          - priority-core
  - name: prose-route
    max_bytes: 92160
    publish_to: prose-authoring-workflow
    includes:
      - prose-batch
```

Each `module` must match a task-module `id`. Each loading-unit `name` must match the lowercase slug grammar `[a-z][a-z0-9]*(-[a-z0-9]+)*`. Names must also be unique after case folding. For each member Skill, files in `rules/` are selected by the optional list `rules`. The field `include_entrypoint` defaults to `true`. Set it to `false` only when a dependency selects a rule file directly. Such a dependency does not activate the Skill. Other declared loading units can be composed through the optional list `includes`. Files shared by several included units are deduplicated, and composition cycles are rejected.

To publish a generated route manifest inside a Skill, name the task module of that Skill in the optional field `publish_to`. A published unit must include that owner's entrypoint. One route index is added to the owner entrypoint, and the route and included batch manifests are placed under `routes/`. The generated files link to the exact installed Skill files for the selected adapter. They are covered by the hash of the owner and by the budget of the loading unit, and managed by the drift and sync commands. When a loading unit is published, no additional native Skill entry is created.

To require that selected routes be published to named owners, a consumer can declare the optional key `required_loading_routes`:

```yaml
required_loading_routes:
  prose-route-field: prose-authoring-workflow
  prose-route-section-markdown: prose-authoring-workflow
```

Each entry has two parts: a loading-unit name and its required owner. The configuration is rejected when the unit is absent, unpublished, or published to another owner. For every adapter selected by a command, the required owner must also target that adapter. An incompatible adapter is reported before any Skill is written. For an adapter that excludes the owner, an ordinary published route that is not required is still skipped. No route is generated by the key `required_loading_routes`. Instead, the owner is selected, and the route generated, through the field `publish_to`. Thus, a consumer can require a delivery path without changing the graph that produces it.

Use small loading units for tool-read batches and composite loading units for complete task routes. A batch limit prevents one tool response from truncating. A route limit constrains the full context activated by the task. Every entrypoint, batch, and route available to the adapter is reported by the command `eutaxis skills budget -c <config> --agent <adapter>`. For a published route, the reported byte total includes its generated manifests. When several owners publish one batch, the batch limit covers the largest owner-specific manifest. Every owner variant is reported by the loading-unit diagnostic. The command `eutaxis skills budget` fails when bytes cross a declared limit or a named rule is absent from the rendered Skill.

## Cumulative instruction chains

Project instruction files can be appended by the agent to one generated target. The total bytes of the target and of the appended files are measured by an instruction chain:

```yaml
instruction_chains:
  - name: codex-largest-project
    agent: global-codex
    sources:
      - /path/to/largest/project/AGENTS.md
    max_bytes: 106496
```

The `agent` value names an entry in `agents`. Relative source paths resolve against `root`. The measured chain includes the generated target, every project source, and the two newline bytes inserted before each project source. Every applicable chain is checked by `eutaxis generate` before any target is written. The generated-target budget and each cumulative-chain budget are printed separately by `eutaxis check`. Both commands fail if a project source is missing, or if a chain exceeds its limit without the option `--ignore-budget`.

## Agent definitions

Each entry in `agents` has the following structure:

```yaml
- name: claude
  enabled: true
  target:
    path: .claude/CLAUDE.md
    header: |
      # CLAUDE.md
      Agent instructions (auto-generated).
    footer: |
      ---
      *Auto-generated by eutaxis.*
  sources:
    - path: docs/instructions/claude-specific.md
```

### Agent fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `name` | string | yes | -- | Identifier for the agent (used in log output). |
| `enabled` | bool | no | `true` | Set to `false` to skip generation for this agent. |
| `target` | mapping | yes | -- | Output file configuration. |
| `sources` | list of source entries | no | `[]` | Agent-specific source files appended after common sources. |
| `max_bytes` | positive integer | no | top-level `max_bytes` or unlimited | Maximum encoded size of this generated target; it does not include project instruction files. |

### Target fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `path` | string | yes | Output file path, relative to the configured root unless absolute. Parent directories are created automatically. |
| `header` | string | no | Text prepended before all source content. |
| `footer` | string | no | Text appended after all source content. |

## Assembly order

The content for each agent is concatenated in this order:

1. `target.header` (trimmed)
2. Each `common_sources` entry, in list order
3. Each agent-specific `sources` entry, in list order
4. The task-module router, when enabled and populated
5. The reference-document section, when populated
6. The rule-index section or pointer, when enabled
7. `target.footer` (trimmed)

Parts are joined with double newlines. The output file ends with a single trailing newline.

## Full example

```yaml
_schema: eutaxis:configuration@2

common_sources:
  - path: docs/instructions/style-rules.md
    sections:
      - "Hard blockers"
  - path: docs/instructions/note-template.md

agents:
  - name: claude
    enabled: true
    target:
      path: .claude/CLAUDE.md
      header: |
        # CLAUDE.md
      footer: |
        ---
        *Auto-generated by eutaxis.*
    sources:
      - path: docs/instructions/claude-workflow.md

  - name: copilot
    enabled: false
    target:
      path: .github/copilot-instructions.md
    sources:
      - path: docs/instructions/copilot-workflow.md
```

With this configuration, `.claude/CLAUDE.md` (the claude agent) is written by the command `eutaxis generate`, and the disabled copilot agent is skipped.

## Global configuration example

In a global configuration, the target path can be absolute while the shared modules come from a separate agent-config repository. The configuration below lies at `~/agent-config/eutaxis.yml`, so its source paths resolve against `~/agent-config`:

```yaml
_schema: eutaxis:configuration@2

common_sources:
  - modules/global/file-authority.md
  - modules/global/git-safety.md
  - modules/global/verification.md

agents:
  - name: global-codex
    target:
      path: ~/.codex/AGENTS.md
      header: |
        # Global Agent Instructions
      footer: |
        ---
        *Generated by eutaxis. Do not edit directly.*
```

To write the file at the absolute target path declared above, run the `generate` command from any folder of the agent-config repository, or with the root named explicitly:

```sh
eutaxis generate --root ~/agent-config
```
