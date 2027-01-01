---
tags: []
aliases:
  - Instruction Assembly API
index: ""
---

# Instruction assembly API

The instruction assembly API is exposed from `eutaxis.instructions`.

## Public imports

```python
from pathlib import Path

from eutaxis.instructions import InstructionGenerator, load_config

config = load_config(Path("eutaxis.yml"))
generator = InstructionGenerator(config)
generator.write_all()
```

## Configuration loading

`load_config(config_path, root=None)` loads a YAML instruction config and returns an `InstructionConfig`. The current format is `_schema: eutaxis:configuration@2`, the value of `CONFIG_SCHEMA`. Legacy version 1 files are also accepted, but declaration sources are admitted only in version 2. The relative source and target paths of the file resolve against `root`. Without `root`, they resolve against the folder of the file. A file kept in `.config/` or in `config/` therefore needs `root`, such as the root returned by `discover_configuration`.

```python
from pathlib import Path

from eutaxis.instructions import load_config

config = load_config(Path("eutaxis.yml"))
```

For a configuration file kept outside the folder against which its paths resolve, pass that folder as `root`:

```python
config = load_config(
    Path("generated/global.yml"),
    root=Path("~/agent-config").expanduser(),
)
```

On the command line, the root and the configuration file are located through [Hodegos](https://github.com/esther-poniatowski/hodegos/blob/main/docs/specification.md). Both are returned by `discover_configuration(root=None, config=None)`. For a command that reads no configuration file, the root alone is returned by `discover_root(root=None)`. `ConfigurationError` is raised by both functions when the request is rejected by Hodegos, and by `discover_configuration` when no configuration file is found. The convention of Eutaxis is declared to Hodegos by `TOOL`. The rules are described in [Root and configuration file](cli-reference.md#root-and-configuration-file).

```python
from eutaxis.instructions import discover_configuration, load_config

root, path = discover_configuration()
config = load_config(path, root=root)
```

## Generation

`InstructionGenerator` renders, writes, and compares instruction outputs.

```python
from eutaxis.instructions import InstructionGenerator

generator = InstructionGenerator(config)

content_by_agent = generator.generate_all()
paths = generator.write_all()
```

Generate or write only one configured output:

```python
content = generator.generate_all(agent_name="codex")
paths = generator.write_all(agent_name="codex")
```

## Stale output checks

`diff_report()` compares generated content to files currently on disk:

```python
for agent, path, differs in generator.diff_report():
    print(agent.name, path, differs)
```

`unified_diff(agent_name)` returns a unified diff for one output:

```python
print(generator.unified_diff("codex"))
```

## Markdown assembly

`MarkdownAssembler` applies source-level transformations:

- YAML frontmatter stripping;
- named section inclusion;
- named section exclusion;
- heading-level offsets.

```python
from pathlib import Path

from eutaxis.instructions import MarkdownAssembler, SourceFile

assembler = MarkdownAssembler()
source = SourceFile(
    path=Path("docs/instructions/style.md"),
    sections=("Hard Rules",),
    heading_offset=1,
)
content = assembler.process(markdown_text, source)
```

## Data models

The main dataclasses are:

| Class | Purpose |
| ----- | ------- |
| `SourceFile` | One Markdown source and its section-processing options. |
| `TargetConfig` | One output path plus optional header and footer. |
| `AgentConfig` | One generated output and its agent-specific sources. |
| `InstructionConfig` | Complete config with root, common sources and agents. |
| `Section` | Parsed Markdown heading block. |

## Errors

All instruction assembly errors inherit from `InstructionError`.

| Error | Raised when |
| ----- | ----------- |
| `ConfigurationError` | The YAML config is missing, is ambiguous, is missing required fields, has invalid types, or declares the retired key `root`. |
| `SourceNotFoundError` | A configured source file does not exist. |
| `BudgetExceededError` | A generated target exceeds its byte budget. |
| `InstructionChainBudgetExceededError` | A cumulative instruction chain exceeds its byte budget. |
| `RejectedLabelError` | A label line violates the label grammar under `strict_rule_labels`. |
| `DeclarationResolutionError` | A structured declaration source cannot be resolved. |

Each error carries the exit status of the CLI in its attribute `exit_code`: `2` for `ConfigurationError` and `SourceNotFoundError`, `1` for the three validation errors, and `1` or `2` for `DeclarationResolutionError`, depending on the cause.
