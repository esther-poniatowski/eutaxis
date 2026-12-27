---
tags: []
aliases:
  - Core Concepts
index: ""
---

# Concepts

Eutaxis solves one problem: a set of modular Markdown rule sets must reach several agent target files on disk without manual duplication. The tool reads one YAML configuration and writes every target. This page introduces the mental model the configuration encodes.

The list of currently supported agents, and the on-disk paths each one uses, is recorded in the [Supported agents](../../README.md#supported-agents) table of the README. The rest of this guide refers to those targets in agent-neutral terms.

## Two compilation surfaces

The configuration drives two distinct compilation paths, each suited to a different activation regime supported by every registered agent:

| Surface | Target shape | Activation | Eutaxis command |
| --- | --- | --- | --- |
| **Cumulative instruction file** | One Markdown file per agent, at a path declared by the configuration. | Loaded into the agent's context on every turn. Every line is always present. | `eutaxis generate` |
| **On-demand Skill artifact** | One directory per rule set, in the native skill directory of each agent. | Loaded only when the skill description matches the active task (model-invoked) or when the user invokes the skill explicitly (user-invoked). | `eutaxis skills install` |

The cumulative surface carries rules that must hold unconditionally — file authority, environment safety, verification policy. The Skill surface carries task-specific rule sets — prose style, mathematical exposition, git workflow conventions. The same configuration drives both: `common_sources` feeds the cumulative file, `task_modules` feeds the Skill compiler.

## Source modules

A **source module** is a Markdown file containing reusable guidance. Source modules live in any directory the configuration references; a typical layout groups them by audience:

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

Module files stay small enough to review independently. A broad file may still be used as a source by selecting named heading sections (see [Source selection](#source-selection) below).

### Source selection

Each source entry in the configuration controls which part of a Markdown file appears in the output:

- include the full file;
- include only named heading sections;
- exclude named heading sections;
- strip YAML frontmatter;
- shift heading levels with `heading_offset`.

Section selection matches heading text exactly and includes the heading plus every nested subsection until the next heading at the same or higher level. Configuration syntax is documented in [Configuration: source entries](configuration.md).

### Rule blocks

A source module states each rule under a label line: `**<label>**:` alone at the start of a line. A label holds lowercase letters, digits and hyphens, and it opens on a letter. The rule block runs from its label line to the next label line or the next heading. Lines inside fenced code never count as a label line or a heading.

Inside a block, three kinds of line open a part of the rule:

- a line opening on ✓ opens a valid statement, and a line opening on ✗ opens an invalid statement;
- a line opening on an italic title, such as `*Why.*` or `*Exception*:`, opens a field;
- any other line after the label line opens the lead, and the lead ends where the first statement or field opens.

Each part runs until the next part opens or the block ends. A line shaped as a label line whose label violates the grammar, such as `**3d-plots**:`, opens no rule. The rejected line still ends the preceding block, and the commands `eutaxis generate`, `eutaxis check` and `eutaxis rule list` report it on standard error.

Rule blocks serve two surfaces: the [rule query](cli-reference.md#rule) and the [progressive disclosure](#progressive-disclosure) of Skills.

## Configuration shape

The configuration declares its format in the key `_schema`, and carries three top-level lists, each tied to one role:

```yaml
_schema: eutaxis:configuration@2
common_sources: [ ... ]    # feeds the cumulative file (always-on)
task_modules:  [ ... ]     # feeds the Skill compiler (on-demand)
agents:        [ ... ]     # one entry per cumulative-file target
```

- **`_schema`** names the format of the file. Version 2 is current; the reader retains version 1 for legacy Markdown-only configurations (see [Configuration: format identifier](configuration.md#format-identifier)).
- **`common_sources`** lists Markdown or structured declaration sources included in every cumulative-file output. Source entries follow the schema above.
- **`task_modules`** lists Markdown source modules eligible for compilation as Skill artifacts. Each entry names the source file and declares enough metadata for the Skill compiler to resolve it.
- **`agents`** lists the cumulative-file targets. Each agent entry declares its output path, optional header and footer, and optional per-agent extra sources.

The configuration below exercises both compilation surfaces — `common_sources` feeds the cumulative file, `task_modules` feeds the Skill compiler:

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

Running `eutaxis generate` against this configuration writes the two cumulative files. Running `eutaxis skills install all` compiles the prose-writing-style module to a Skill on every registered adapter, provided the module's frontmatter declares the source schema below.

## Source schema for task_modules

Every Markdown file listed under `task_modules` must declare four frontmatter fields. The compiler refuses to emit a Skill from a file that omits any required field; the failure is loud, not silent.

| Field | Required | Allowed values | Role |
| --- | --- | --- | --- |
| `name` | yes | slug (lowercase, hyphen-separated) | Skill directory name and frontmatter identifier. |
| `description` | yes | one-line string | Description surfaced to the agent's skill picker. Determines model-invocation activation. |
| `invocation` | yes | non-empty list of `user`, `model` | Permitted invocation routes (see [Invocation routes](#invocation-routes) below). |
| `failure-mode` | yes | `silent`, `visible` | Silent-failure classification per the [failure-mode-as-source-field](../adr/failure-mode-as-source-field.md) ADR. |
| `required-visibility` | required when `failure-mode: silent`; forbidden otherwise | `pre-invocation`, `pre-action` | Distinguishes rules that must be visible before the model decides which procedure applies from rules that must be visible before the first irreversible action. |
| `model-activation-reason` | no; allowed only when `failure-mode: silent` and `invocation` includes `model` | non-blank string | States why the author of a silent source accepts model-judgment activation, as required by the [model-activation-of-silent-sources](../adr/model-activation-of-silent-sources.md) ADR. |
| `disclosure` | no | `inline` (default), `progressive` | Layout of the compiled Skill (see [Progressive disclosure](#progressive-disclosure) below). |

The frontmatter block below declares every required field for a Skill-eligible source module:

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

The `invocation` list controls which activation routes each compiled Skill artifact permits:

- `[user]` — the agent cannot pick the skill from its description; only explicit user invocation activates it.
- `[user, model]` (or `[model, user]`) — both routes are available: the agent may select the skill when its description matches the active task, and the user may invoke it explicitly.

The per-adapter translation (which native frontmatter key, which sibling file, which manifest field) is handled by the registered adapter for each agent. Authoring stays agent-neutral; the [regime-and-permission-mapping](../adr/regime-and-permission-mapping.md) ADR records the translation contract.

### Failure-mode gate

The compiler refuses two placements:

- A source with `failure-mode: silent` cannot ship as a Skill that admits model invocation (`"model"` in `invocation`). The model-judgment activation gate provides no visibility guarantee before the first irreversible action.
- A source with `failure-mode: silent` and `required-visibility: pre-invocation` cannot ship as any Skill. The rule must be visible *before* the agent decides which procedure applies; only the always-on cumulative file provides that guarantee.

Both refusals raise a typed error naming the source path and the violated rule. There is no `--force` escape. A silent source is exempt from both refusals when it declares a non-blank `model-activation-reason` and its `invocation` includes `model`. The author of that source writes a Skill description that names each operation governed by the rules of the source, as the [model-activation-of-silent-sources](../adr/model-activation-of-silent-sources.md) ADR requires. The field is invalid on a `visible` source, with a blank reason, or without the `model` route; each of these declarations raises `FailureModeError` at render time. The full rationale is recorded in the [failure-mode-as-source-field](../adr/failure-mode-as-source-field.md) ADR; the upstream activation-regime model is in [silent-failure-rules-as-always-on](../adr/silent-failure-rules-as-always-on.md).

### Progressive disclosure

A Skill compiled from a large module places every rule in the context of the agent, although one task may apply only a few of them. Therefore, the field `disclosure: progressive` splits the compiled Skill into an index and one file per [rule block](#rule-blocks):

- `SKILL.md` keeps the headings and every line outside a rule block, and an index replaces each run of consecutive rules. Each index entry gives the label, the first ✓ line and a link to the file of the rule.
- `rules/<label>.md` holds the whole rule block: the label line, the statements and every field.

Each emitted file is covered by the ownership marker. Consequently, `eutaxis skills diff` reports a rule file when it differs from the render or when the render no longer produces it. The next `eutaxis skills install` replaces or removes that file. A module without labels compiles identically in both layouts. The [rule-level-access](../adr/rule-level-access-to-modules.md) ADR justifies this layout.

### Links between modules

A source module links to sibling modules and to other files by relative Markdown links. Each compiled Skill is installed in its own directory. Therefore, the compiler rewrites each relative link of `SKILL.md` and of each rule file:

- when the target is the source of another Skill of the same configuration, the link points to the `SKILL.md` of that Skill, relative to the emitting file;
- when the target is any other file on disk, such as an always-on module, the link takes the absolute path of the target;
- when the target does not exist, it keeps its text, and the commands `skills show`, `skills install` and `skills diff` report it with the file and the line of the link.

Each rewritten target keeps its fragment, such as `#^anchor`. Five kinds of link keep their text: absolute URLs, `mailto:` targets, absolute paths, pure fragments, and links inside code spans or fenced code. Consequently, an illustrative link in a module must sit in a code span to stay unreported: `[link text](path/to/note)`. The rewrite reads only the sources and the files on disk, so `eutaxis skills diff` reports no drift right after an install. The ADR on [links between modules](../adr/cross-module-links-in-skills.md) justifies these targets.

## Project-level and global use

The same machinery powers two deployment patterns, distinguished by where `root` points and where the targets sit:

- **Project-level.** The configuration file lives at the project root; relative paths resolve against the project tree; cumulative-file targets are project-local. Each project owns its own agent instruction files. This is the pattern produced by `eutaxis init`.
- **Global.** The configuration file lives outside any single project (typically under a personal configuration repository); `root` points at that repository; cumulative-file targets are absolute paths to each agent's global instruction file. One configuration writes the instruction files every project inherits.

Both patterns share the same `task_modules` mechanism: Skill artifacts land in the user-scope skill directory of each registered agent by default, or in the project-scope skill directory when `--scope project` is passed to `eutaxis skills install`. The concrete directory paths are listed in the [Supported agents](../../README.md#supported-agents) table.

## Lifecycle

A typical maintenance loop touches three commands:

1. **Edit a source module.** Modify the Markdown content under `docs/instructions/` (or wherever the configuration's `root` points).
2. **Regenerate.** Run `eutaxis generate -c <config>` for cumulative-file edits, or `eutaxis skills install all -c <config>` for `task_modules` edits, or both.
3. **Verify.** Run `eutaxis check -c <config>` and `eutaxis skills diff -c <config>` in CI or locally to detect drift between the rendered output and the on-disk targets.

Generated cumulative files carry a header comment marking them as generated; manual edits are reverted on the next `generate`. Installed Skill directories carry a dual ownership marker (`x-eutaxis-owned` frontmatter key plus `.eutaxis-owned.json` sidecar); manual edits inside a Skill directory are detected as drift and overwritten on the next `skills install`. See the [dual-ownership-marker](../adr/dual-ownership-marker.md) ADR for the marker design.

## Compatibility layer

The public Python API lives under `eutaxis.instructions` (configuration loading, Markdown transformations, generation, exceptions). The older `eutaxis.generate` module remains available as a thin facade for scripts and tests that imported the first implementation. New code calls `eutaxis.instructions` directly.
