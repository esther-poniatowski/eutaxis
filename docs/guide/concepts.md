---
tags: []
aliases:
  - Core Concepts
index: ""
---

# Concepts

Eutaxis solves one problem: a set of modular Markdown rule sets must reach several agent target files on disk without manual duplication. Every target is written by the tool from one YAML configuration. This page introduces the mental model encoded by the configuration.

The list of currently supported agents, with the on-disk paths used by each one, is recorded in the [Supported agents](../../README.md#supported-agents) table of the README. The rest of this guide refers to those targets in agent-neutral terms.

## Two compilation surfaces

Two distinct compilation paths are driven by the configuration. Each path is suited to a different activation regime, supported by every registered agent:

| Surface | Target shape | Activation | Eutaxis command |
| --- | --- | --- | --- |
| **Cumulative instruction file** | One Markdown file per agent, at a path declared by the configuration. | Loaded into the agent's context on every turn. Every line is always present. | `eutaxis generate` |
| **On-demand Skill artifact** | One directory per rule set, in the native skill directory of each agent. | Loaded only when the skill description matches the active task (model-invoked) or when the user invokes the skill explicitly (user-invoked). | `eutaxis skills install` |

The cumulative surface carries rules that must hold unconditionally — file authority, environment safety, verification policy. The Skill surface carries task-specific rule sets — prose style, mathematical exposition, git workflow conventions. Both are driven by the same configuration: the cumulative file is fed by `common_sources`, and the Skill compiler by `task_modules`.

## Source modules

A **source module** is a Markdown file containing reusable guidance. Source modules can live in any directory referenced by the configuration; in a typical layout, they are grouped by audience:

```text
docs/instructions/
  globals/
    file-authority.md
    environment-safety.md
    verification.md
  tasks/
    prose-writing-style.md
    mathematical-exposition.md
    git-workflows.md
```

Module files should stay small enough to be reviewed independently. A broad file can still be used as a source by selecting named heading sections (see [Source selection](#source-selection) below).

### Source selection

The part of a Markdown file that appears in the output is controlled by its source entry in the configuration:

- include the full file;
- include only named heading sections;
- exclude named heading sections;
- strip YAML frontmatter;
- shift heading levels with `heading_offset`.

Section selection matches heading text exactly and includes the heading plus every nested subsection until the next heading at the same or higher level. Configuration syntax is documented in [Configuration: source entries](configuration.md).

### Rule blocks

To be recognized as a rule block, a rule of a source module must be stated under a label line: `**<label>**:` alone at the start of a line. A label must hold only lowercase letters, digits and hyphens, and must open on a letter. The rule block runs from its label line to the next label line or the next heading. Lines inside fenced code never count as a label line or a heading.

Inside a block, each part of the rule is opened by one of three kinds of line:

- a line opening on ✓ opens a valid statement, and a line opening on ✗ opens an invalid statement;
- a line opening on an italic title, such as `*Why.*` or `*Exception*:`, opens a field;
- any other line after the label line opens the lead, and the lead ends where the first statement or field opens.

Each part runs until the next part opens or the block ends. A line shaped as a label line whose label violates the grammar, such as `**3d-plots**:`, opens no rule. The rejected line still ends the preceding block, and is reported on standard error by the commands `eutaxis generate`, `eutaxis check` and `eutaxis rule list`.

Rule blocks serve two surfaces: the [rule query](cli-reference.md#rule) and the [progressive disclosure](#progressive-disclosure) of Skills.

## Configuration shape

The configuration declares its format in the key `_schema`, and carries three main top-level lists, each tied to one role:

```yaml
_schema: eutaxis:configuration@2
common_sources: [ ... ]    # feeds the cumulative file (always-on)
task_modules:  [ ... ]     # feeds the Skill compiler (on-demand)
agents:        [ ... ]     # one entry per cumulative-file target
```

- **`_schema`** names the format of the file. Version 2 is current; version 1 is still read for legacy Markdown-only configurations (see [Configuration: format identifier](configuration.md#format-identifier)).
- **`common_sources`** lists Markdown or structured declaration sources included in every cumulative-file output. Source entries follow the schema above.
- **`task_modules`** lists the source modules eligible for compilation as Skill artifacts. Each entry names the source file and declares enough metadata for the Skill compiler to resolve it.
- **`agents`** lists the cumulative-file targets. Each agent entry declares its output path, optional header and footer, and optional per-agent extra sources.

Both compilation surfaces are used in the configuration below, where the cumulative file is fed by `common_sources` and the Skill compiler by `task_modules`:

```yaml
_schema: eutaxis:configuration@2

common_sources:
  - path: docs/instructions/globals/file-authority.md
  - path: docs/instructions/globals/verification.md

task_modules:
  - id: prose-writing-style
    title: Prose writing style
    path: docs/instructions/tasks/prose-writing-style.md
    trigger: when drafting or revising documentation, articles, or long-form prose

agents:
  - name: codex
    target:
      path: AGENTS.md
  - name: claude
    target:
      path: .claude/CLAUDE.md
```

To write the two cumulative files of this configuration, run `eutaxis generate`. To compile the prose-writing-style module to a Skill on every registered adapter, run `eutaxis skills install all`, provided that the fields required by the source schema below are declared in the frontmatter of the module.

## Source schema for task_modules

Every Markdown file compiled from `task_modules` must declare four frontmatter fields. No Skill is emitted from a file that omits any required field; the failure is loud, not silent.

| Field | Required | Allowed values | Role |
| --- | --- | --- | --- |
| `name` | yes | slug (lowercase, hyphen-separated) | Skill directory name and frontmatter identifier. |
| `description` | yes | one-line string | Description surfaced to the agent's skill picker. Determines model-invocation activation. |
| `invocation` | yes | non-empty list of `user`, `model` | Permitted invocation routes (see [Invocation routes](#invocation-routes) below). |
| `failure-mode` | yes | `silent`, `visible` | Silent-failure classification per the [failure-mode-as-source-field](../adr/failure-mode-as-source-field.md) ADR. |
| `required-visibility` | required when `failure-mode: silent`; forbidden otherwise | `pre-invocation`, `pre-action` | Distinguishes rules that must be visible before the model decides which procedure applies from rules that must be visible before the first irreversible action. |
| `model-activation-reason` | no; allowed only when `failure-mode: silent` and `invocation` includes `model` | non-blank string | States why the author of a silent source accepts model-judgment activation, as required by the [model-activation-of-silent-sources](../adr/model-activation-of-silent-sources.md) ADR. |
| `disclosure` | no | `inline` (default), `progressive` | Layout of the compiled Skill (see [Progressive disclosure](#progressive-disclosure) below). |

Every required field of a Skill-eligible source module is declared in the frontmatter block below:

```markdown
---
name: prose-writing-style
description: How to write expository prose — documentation, articles, long-form text.
invocation: [model, user]
failure-mode: visible
---

# Prose writing style

...
```

### Invocation routes

The activation routes of each compiled Skill are set by the list `invocation`:

- `[user]` — the agent cannot pick the skill from its description; it is activated only by explicit user invocation.
- `[user, model]` (or `[model, user]`) — both routes are available: the agent may select the skill when its description matches the active task, and the user may invoke it explicitly.

The per-adapter translation (which native frontmatter key, which sibling file, which manifest field) is handled by the registered adapter for each agent. Authoring stays agent-neutral; the translation contract is recorded in the [regime-and-permission-mapping](../adr/regime-and-permission-mapping.md) ADR.

### Failure-mode gate

Two placements are refused by the compiler:

- A source with `failure-mode: silent` cannot ship as a Skill that admits model invocation (`"model"` in `invocation`). Visibility before the first irreversible action is not guaranteed by the model-judgment activation gate.
- A source with `failure-mode: silent` and `required-visibility: pre-invocation` cannot ship as any Skill. The rule must be visible *before* the agent decides which procedure applies; that guarantee is provided only by the always-on cumulative file.

Both refusals raise a typed error naming the source path and the violated rule. Neither refusal can be bypassed with `--force`. A silent source is exempt from both refusals when it declares a non-blank `model-activation-reason` and its `invocation` includes `model`. The author of that source must write a Skill description that names each operation governed by the rules of the source, as required by the [model-activation-of-silent-sources](../adr/model-activation-of-silent-sources.md) ADR. The field is invalid on a `visible` source, with a blank reason, or without the `model` route; each of these declarations raises `FailureModeError` at render time. The full rationale is recorded in the [failure-mode-as-source-field](../adr/failure-mode-as-source-field.md) ADR; the upstream activation-regime model is in [silent-failure-rules-as-always-on](../adr/silent-failure-rules-as-always-on.md).

### Progressive disclosure

A Skill compiled from a large module places every rule in the context of the agent, although one task might apply only a few of them. Therefore, the compiled Skill can be split by the field `disclosure: progressive` into an index and one file per [rule block](#rule-blocks):

- `SKILL.md` keeps the headings and every line outside a rule block, and each run of consecutive rules is replaced by an index. Each index entry gives the label, the first ✓ line and a link to the file of the rule.
- `rules/<label>.md` holds the whole rule block: the label line, the statements and every field.

Each emitted file is covered by the ownership marker. Consequently, a rule file is reported by the command `eutaxis skills diff` when the file differs from the render or is no longer produced by the render. That file is replaced or removed by the next `eutaxis skills install`. A module without labels compiles identically in both layouts. The progressive layout is justified in the [rule-level-access](../adr/rule-level-access-to-modules.md) ADR.

### Links between modules

A source module can link to sibling modules and to other files by relative Markdown links. Each compiled Skill is installed in its own directory. Therefore, each relative link of `SKILL.md` and of each rule file is resolved by the compiler:

- when the target is the source of another Skill of the same configuration, the link points to the `SKILL.md` of that Skill, relative to the emitting file, provided that the Skill is installed for the same adapter; otherwise, the link takes the absolute path of the source;
- when the target is any other file on disk, such as an always-on module, the link takes the absolute path of the target;
- when the target does not exist, it keeps its text, and is reported by the commands `skills show`, `skills install` and `skills diff` with the file and the line of the link.

Each rewritten target keeps its fragment, such as `#^anchor`. Five kinds of link keep their text: absolute URLs and other targets with a scheme, such as `mailto:`, absolute paths, pure fragments, links to a file of the Skill itself, and links inside code spans or fenced code. Consequently, an illustrative link in a module must sit in a code span to stay unreported: `[link text](path/to/note)`. Only the sources and the files on disk are read by the rewrite, so no drift is reported by `eutaxis skills diff` right after an install. The targets of the rewritten links are justified in the ADR on [links between modules](../adr/cross-module-links-in-skills.md).

## Project-level and global use

Two deployment patterns are powered by the same machinery, and distinguished by the root of the command and by the location of the targets:

- **Project-level.** The configuration file lies at the project root, in its subfolder `.config/`, or in its subfolder `config/`; relative paths resolve against the project tree; cumulative-file targets are project-local. Each project owns its own agent instruction files. This is the pattern produced by `eutaxis init`.
- **Global.** The configuration file lives outside any single project (typically under a personal configuration repository); the root of the command is that repository; cumulative-file targets are absolute paths to each agent's global instruction file. The instruction files inherited by every project are written from one configuration.

Both patterns share the same `task_modules` mechanism: by default, Skill artifacts land in the scope declared by the frontmatter field `scope_default` of the source, which is `user` when the field is absent. To install them in the project-scope skill directory, pass `--scope project` to `eutaxis skills install`. The concrete directory paths are listed in the [Supported agents](../../README.md#supported-agents) table.

## Lifecycle

A typical maintenance loop has three steps:

1. **Edit a source module.** Modify the Markdown content under `docs/instructions/` (or in the folder that holds the source modules under the root of the command).
2. **Regenerate.** Run `eutaxis generate -c <config>` for cumulative-file edits, or `eutaxis skills install all -c <config>` for `task_modules` edits, or both.
3. **Verify.** Run `eutaxis check -c <config>` and `eutaxis skills diff -c <config>` in CI or locally to detect drift between the rendered output and the on-disk targets.

Manual edits of a generated cumulative file are overwritten by the next `eutaxis generate`. To mark the file as generated, declare a notice in `target.header` or `target.footer`. Installed Skill directories carry a dual ownership marker (`x-eutaxis-owned` frontmatter key plus `.eutaxis-owned.json` sidecar); manual edits inside a Skill directory are detected as drift and overwritten on the next `skills install`. See the [dual-ownership-marker](../adr/dual-ownership-marker.md) ADR for the marker design.

## Compatibility layer

The public Python API lives under `eutaxis.instructions` (configuration loading, Markdown transformations, generation, exceptions). The older `eutaxis.generate` module remains available as a thin facade for scripts and tests that imported the first implementation. New code should call `eutaxis.instructions` directly.
