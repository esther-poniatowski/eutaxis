---
tags: []
aliases:
  - Project Scaffolding
index: ""
---

# Project scaffolding

Reusable instruction templates are owned by `eutaxis`. Project-specific instructions, generated or edited, are owned by the projects.

To create a starter Codex instruction layout, run `eutaxis init` inside a project repository:

```sh
eutaxis init --template codex-project
```

For a project that should synchronize shared instructions across Codex and Claude Code, use:

```sh
eutaxis init --template multi-agent-project
```

The following files are created from the default template:

```text
AGENTS.md
eutaxis.yml
docs/instructions/project-overview.md
docs/instructions/repository-layout.md
docs/instructions/tasks/programming.md
```

In every template, the first key of `eutaxis.yml` is `_schema: eutaxis:configuration@2`. This format identifier is defined in the [configuration guide](configuration.md).

The scaffold is written to the [root](cli-reference.md#root-and-configuration-file): the folder given with `--root`, or the current folder outside any project that already holds a configuration file. Existing files are not overwritten unless `--force` is supplied.

Template ownership stays in `eutaxis`; project-specific content should be edited and maintained in the project repository after scaffolding.
