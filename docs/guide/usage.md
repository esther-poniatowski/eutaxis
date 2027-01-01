---
tags: []
aliases:
  - Usage
index: ""
---

# Usage

This page sequences the operations performed by a maintainer on an eutaxis configuration, from first setup to ongoing maintenance. The mental model presented in [Concepts](concepts.md) is assumed. For command-by-command reference (options, exit codes), see [CLI Reference](cli-reference.md). For the YAML schema reference, see [Configuration](configuration.md).

## Get started

The first three steps take a fresh project from no configuration to one generated cumulative instruction file. The fourth step is optional and covers on-demand Skill artifacts.

### 1. Install eutaxis

Follow [Installation](installation.md) for prerequisites and source-install instructions. Verify with:

```sh
eutaxis info
```

### 2. Author or scaffold a configuration

The fastest path is the project scaffolder:

```sh
eutaxis init --template codex-project
```

Three items are written by the command from the default template: a starter configuration file `eutaxis.yml`, an `AGENTS.md` placeholder, and a `docs/instructions/` tree. Three templates are available; see [Project scaffolding](project-scaffolding.md) for the differences between them.

A configuration may also be written by hand, as `eutaxis.yml` at the project root, in its subfolder `.config/`, or in its subfolder `config/`. The format of the configuration file is declared in the first key `_schema`, as stated in the section on the [format identifier](configuration.md#format-identifier). Two shared sources and one cumulative-file target are declared in the minimal configuration below:

```yaml
_schema: eutaxis:configuration@2

common_sources:
  - path: docs/instructions/file-authority.md
  - path: docs/instructions/environment-safety.md

agents:
  - name: codex
    target:
      path: AGENTS.md
```

### 3. Generate the cumulative instruction file

To write the cumulative instruction file, run the `generate` command from any folder of the project:

```sh
eutaxis generate
```

The file is written at the path declared under `agents[0].target.path` (the project `AGENTS.md` in the example above). The on-disk path is also reported by `eutaxis list`.

The project root is found as the nearest folder, from the current folder upward, that holds `eutaxis.yml` at one of its places, and every path of the configuration file resolves against that root. To name the root explicitly, pass the root option `--root` or set the environment variable `EUTAXIS_ROOT`. To use a configuration file kept elsewhere, pass the configuration option `-c`; see [Root and configuration file](cli-reference.md#root-and-configuration-file). The same resolution serves `check`, `list`, `scan`, `rule` and the `skills` subcommands.

### 4. Compile on-demand rule sets to Skills (optional)

This step applies only when the configuration's `task_modules` list is non-empty and the referenced files carry the source-schema frontmatter (`invocation`, `failure-mode`, optionally `required-visibility`). See [Concepts: source schema](concepts.md) for the schema, and [Concepts: failure-mode gate](concepts.md) for the placement rules.

Inspect the configured Skill sources first:

```sh
eutaxis skills list
```

The invocation routes and the failure-mode tag of each source are printed on one line, so a misclassified source can be found before any artifact is written.

Preview the complete configured Skill set:

```sh
eutaxis skills sync
```

One planned state is reported for every target. Pass the apply flag only after reviewing those states:

```sh
eutaxis skills sync --apply
```

In apply mode, one directory is created for each rule set, under the user-level Skill root of every registered agent. When the command is run again, identical files are produced. After a successful run, the names managed by this configuration are recorded. The directory of a retired name can be removed by a later run only while that directory retains an Eutaxis ownership marker. Each name claimed by another configuration is protected from removal by the record of that configuration. Every unmarked directory remains unchanged. The concrete paths are listed in the [agent table](../../README.md).

## Author always-on globals

The cumulative instruction file carries rules that must hold on every turn. Its content is defined by the list `common_sources` in the configuration.

### Project-local versus global targets

Two deployment patterns differ only in the repository that holds the configuration and in the target paths:

- **Project-local.** The configuration sits in the project; source and target paths are relative to the project root.
- **Global.** The configuration sits in a personal configuration repository, such as `~/agent-config/eutaxis.yml`; source paths are relative to that repository; target paths are absolute paths to each agent's global instruction file (see the [Supported agents](../../README.md#supported-agents) table for the per-agent paths). The commands must run from that repository, or the repository must be named, for instance with `--root ~/agent-config`.

The global pattern is illustrated by the configuration below, with two agent outputs:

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
  - name: global-claude
    target:
      path: ~/.claude/CLAUDE.md
      header: |
        # Global Claude Code Instructions
```

### Header and footer

A `target.header` block is prepended before the assembled body; a `target.footer` block is appended after it. Both are optional. Use them for top-level titles, generated-file warnings, or attribution.

### Multiple agent outputs from one configuration

Any number of agent outputs can be declared in a single configuration. One cumulative file is produced from each entry under `agents`:

```yaml
agents:
  - name: codex
    target:
      path: AGENTS.md
  - name: claude
    target:
      path: .claude/CLAUDE.md
  - name: copilot
    target:
      path: .github/copilot-instructions.md
```

All enabled outputs are generated. To restrict generation to one agent:

```sh
eutaxis generate --agent codex
```

To skip an output without removing it from the configuration, set `enabled: false` on the agent entry. The remaining outputs are still generated.

### Section extraction from a broader source

To extract only named sections of a broader Markdown file, list their headings under the key `sections` of the source entry:

```yaml
common_sources:
  - path: docs/instructions/style-rules.md
    sections:
      - "Hard blockers"
      - "Formatting"
```

Each listed heading must match the heading text exactly, and every nested subsection is included until the next heading at the same or higher level. YAML frontmatter in the source file is stripped automatically.

To remove named sections from an otherwise included file, use the complementary field `exclude_sections`. To shift the heading levels of the extracted content when embedding it inside another structure, use the field `heading_offset`. Full syntax is documented in [Configuration: source entries](configuration.md).

### Fail on malformed rule labels

When a label line violates the [label grammar](concepts.md#rule-blocks), that line defines no rule. Consequently, that line is omitted from the rule index, the rule query and the split Skills. Each such line is reported on standard error by the commands `eutaxis generate` and `eutaxis check`. To make a CI run fail on any malformed label, set the top-level key below, under which both commands exit with code `1` on a rejected line:

```yaml
strict_rule_labels: true
```

### Suppress the task-modules pointer section

When `task_modules` is populated and is also compiled to Skills, the pointer section of the default cumulative file is redundant. To suppress that section while keeping the list available for the Skills compiler, set `task_modules_router_enabled: false` at the top level of the configuration:

```yaml
task_modules_router_enabled: false
task_modules:
  - id: prose-writing-style
    ...
```

The pointer section is then omitted from the cumulative file, and the same Skill artifacts are still produced by the Skill commands.

## Author on-demand rule sets as Skills

To compile a task module as a Skill, give its source file the source-schema frontmatter. Then run `eutaxis skills install <name>` or `eutaxis skills sync --apply`.

### Required source-schema frontmatter

Every Markdown file listed under `task_modules` must declare:

```markdown
---
name: prose-writing-style
description: How to write expository prose — documentation, articles, long-form text.
invocation: [model, user]
failure-mode: visible
---
```

The four required fields and their roles are documented in [Concepts: source schema](concepts.md). When a required field is missing from a source, a typed error names the file and the missing field. Two placements are refused by the failure-mode gate; both refusals carry the source path and the violated rule.

### Render a single Skill before installing

```sh
eutaxis skills show <name> --agent claude
```

The rendered `SKILL.md` and any sibling files are printed to stdout, and no file is written to disk. To confirm the frontmatter and body before an install, read that output.

### Install one Skill or every Skill

```sh
eutaxis skills install <name> --agent claude
eutaxis skills install all
```

Without `--agent`, the Skill is installed for every registered adapter (see the [Supported agents](../../README.md#supported-agents) table for the current set). Without `--scope`, the scope is the `scope_default` declared by the source (typically `user`, the user-scope skill directory of each agent); under `--scope project`, the Skill is written into the project-scope skill directory of the root instead. To send the project-scope artifacts to another project, pass the target-project option `--target-project <folder>`; the sources still resolve against the root.

When the named Skill belongs to a published loading route, the complete route is refreshed in the owner's scope. When the named Skill is a member of a route, each owner whose manifest names that member is also refreshed. On write failure, the complete route is restored. A member cannot be uninstalled while it is required by an installed route owner.

### Split a large rule set into one file per rule

Every rule of a large module is loaded at once by the Skill compiled from that module. To compile an index in `SKILL.md` and one file per rule under `rules/` instead, declare the frontmatter field `disclosure: progressive`:

```markdown
---
name: prose-writing-style
description: How to write expository prose — documentation, articles, long-form text.
invocation: [model, user]
failure-mode: visible
disclosure: progressive
---
```

To replace the installed Skill with the [split layout](concepts.md), run `eutaxis skills install <name>` or `eutaxis skills sync --apply`. When a rule disappears from the source, its rule file is removed by the following run. Before that run, the obsolete file is reported by `eutaxis skills diff`.

### Detect drift

```sh
eutaxis skills diff
```

Each rendered Skill artifact is compared against its installed directory, and any drift is reported. On drift, the command exits with code `1`, so it can be used as a CI check. Each relative link whose target does not exist is also reported on standard error, with the source file and the line of the link. Such a link is kept as written in the installed Skill, as described in [Links between modules](concepts.md#links-between-modules).

### Uninstall

```sh
eutaxis skills uninstall <name> --agent claude
```

A directory without the dual ownership marker of Eutaxis is removed only under the force option `--force`.

## Read one rule

In a linter finding or a review comment, a rule is named by its label. Consequently, the repair needs that rule alone, and often one field of it. To print that rule without loading its module, use the rule query. The deployed Skills are read by the first command below, and the authored module by the second:

```sh
eutaxis rule show calibrate-assertion --part exception
eutaxis rule show calibrate-assertion --root .
```

The first form can be run from any working directory. With the second form, the location is reported as a Markdown source file and line range, or as a declaration-manifest identifier and line range in authenticated rendered Markdown. When a Markdown entry limits its scope, only admitted rules are reported.

To list every label with its first ✓ line, run the command `eutaxis rule list`. Malformed label lines appear on standard error. To restrict the checklist to one declared route, pass `--loading-unit <name> -c <config>`. The flags and the part keys are defined in the reference of the [rule command](cli-reference.md#^rule-command).

## Verify and maintain

The recurring maintenance loop is covered by three checks and one inspection command.

### Detect cumulative-file drift

```sh
eutaxis check
eutaxis check --diff
```

The status `OK` or `OUTDATED` is reported per agent by the first form, which exits with code `1` when any output differs from the rendered content or exceeds its budget. To print a unified diff for each `OUTDATED` output, pass the flag `--diff`.

### Detect Skill-artifact drift

```sh
eutaxis skills diff
```

Drift is detected as by `check`, for Skill directories instead of cumulative files, with equivalent exit codes.

### Detect registry drift

```sh
eutaxis scan
```

The Markdown files registered in the configuration are compared against the files present in the directories walked by the command. Three groups are reported: registered-and-present, unregistered-and-present, and registered-but-missing. The command exits with code `1` when either of the latter two groups is non-empty, or when a discovered file has malformed frontmatter.

Instruction files whose frontmatter declares `enabled: false` are skipped in the unregistered-present report. A draft file can thus stay unregistered without being reported.

To preview a YAML snippet that would register every unregistered file under `common_sources`:

```sh
eutaxis scan --register
```

The on-disk configuration is never rewritten. The snippet is printed to stdout for manual review and paste.

### Inspect the configuration

```sh
eutaxis list
```

Every agent entry is printed with its enabled status, its resolved target path, and any agent-specific sources. To audit the outputs declared by a configuration before running `generate`, read this list.

## Advanced patterns

### Override `description` from a source's frontmatter

When the field `description` is absent from a `task_modules` entry, its value is read from the referenced file's YAML frontmatter. A configuration-level value, when present, always prevails as an explicit override. When both are absent, a typed error names the offending module.

### Python API

To embed generation in another tool, use the Python API:

```python
from pathlib import Path

from eutaxis.instructions import InstructionGenerator, load_config

config = load_config(Path("eutaxis.yml"))
generator = InstructionGenerator(config)
generator.write_all()
```

For configuration loading, Markdown transformations, and exception types, see [Instruction assembly API](../api/instructions.md).

### Diagnostics

```sh
eutaxis info       # version + platform
eutaxis --version  # version only
```

### Built-in commands subsystem

The `eutaxis commands` subsystem covers built-in skills whose body is authored as a Markdown template with shell-backed actions. One entry is currently available, `clean-memory`:

```sh
eutaxis commands install clean-memory
eutaxis ops clean-memory --agent claude
```

With the first form, the skill is installed into the user-scope skill directory of every registered agent, and registered. With the second form, the underlying operation is run directly; the same operation is invoked by the action of the installed skill.

The commands subsystem is distinct from the config-driven `skills` subcommand: the sources of `commands` are discovered in three layers, namely the built-in commands of the package, `~/.eutaxis/commands/` and `<project>/.eutaxis/commands/`; the sources of `skills` are discovered in the `task_modules` list of an instruction-assembly configuration.
