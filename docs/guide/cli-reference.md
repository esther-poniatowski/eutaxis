---
tags: []
aliases:
  - CLI Reference
index: ""
---

# CLI reference

## Global options

| Flag | Short | Effect |
|------|-------|--------|
| `--version` | `-v` | Print the package version and exit. |
| `--help` | | Print top-level help and exit. |

## Root and configuration file

One root folder is resolved by every command that works on a project. The configuration file is looked up below the root, and the relative paths written in the configuration file resolve against the root. The root and the configuration file are located by [Hodegos](https://github.com/esther-poniatowski/hodegos/blob/main/docs/specification.md), as stated in its specification. The root is the first answer in this order:

1. the root option `--root` (`-r`);
2. the environment variable `EUTAXIS_ROOT`, when it is set and not empty;
3. the nearest folder, from the current folder upward, that holds `eutaxis.yml` at one of its places;
4. the current folder.

The places of a folder are the file `eutaxis.yml` in the folder, in its subfolder `.config/`, and in its subfolder `config/`, as stated in the [specification of Hodegos](https://github.com/esther-poniatowski/hodegos/blob/main/docs/specification.md). The file `pyproject.toml` is not read by Eutaxis. A configuration file kept in another folder, such as `shared/`, must be named with the configuration option `--config`.

Through the ancestor search of step 3, a command can run from any subfolder of a project. In editors and continuous integration, the root can be set by the environment variable without a change of command.

The configuration file is named `eutaxis.yml`. Without the configuration option `--config` (`-c`), `eutaxis.yml` is read at the one place of the root that holds it. When two places hold one, the command stops with an error that names both files. When no place holds one, the command stops with an error that names the places: every source and every output is declared in the configuration file, so Eutaxis has no built-in defaults. Without the option `--config`, two places holding `eutaxis.yml` are a configuration error for every command that resolves a root, including the commands that read no configuration file, such as `init`.

A path given on the command line, including the value of `--config`, is relative to the current folder. A path written in the configuration file is relative to the root, so the file can move between the places of the root without an edit. A configuration file that declares the retired key `root` is a configuration error. A configuration file whose key `_schema` is absent or unsupported is a configuration error too, and the message names the current value; see [Configuration: format identifier](configuration.md#format-identifier).

## Exit statuses

Three exit statuses are shared by the commands:

- `0` -- the command succeeded, and its check, if any, found no problem;
- `1` -- a check or a validation found a problem: an outdated output, a drifted artifact, an exceeded budget, a rejected label under `strict_rule_labels`, or a source rejected by the [failure-mode gate](../adr/failure-mode-as-source-field.md);
- `2` -- a usage or configuration error prevented the command from running as asked: an unknown option or name, an invalid or missing configuration file, a configuration file without a supported identifier in its key `_schema`, a declared source that is missing or malformed, a corrupted state file, a file that may be replaced only under `--force`, or a missing confirmation.

Status `3` is added by two groups of commands. For the commands `skills` and `commands`, it reports an operational failure without a more specific status, such as an unreadable file. For the command `declarations explain`, its meaning is given in the section of that command. A declined confirmation of `ops clean-memory` exits with status `1`.

## Files and confirmations

Derived files, such as a generated instruction file or an Eutaxis-owned Skill directory, are overwritten by the command that derives them. Only under the force option `--force` can a command replace or delete a file that it cannot regenerate, such as an edited scaffold file or a Skill directory without an Eutaxis ownership marker.

Before a command such as `ops clean-memory` deletes files outside its outputs, the files are listed and a confirmation is requested on a terminal. To answer the confirmation in advance, pass the confirmation option `--yes`. Without a terminal and without `--yes`, the command stops with status `2`.

## Commands

### `info`

Print version and platform diagnostics.

```sh
eutaxis info
```

Takes no arguments or options.

---

### `generate`

Assemble agent instruction files from modular prompt sources.

```sh
eutaxis generate [-c <config-file>] [--root <folder>]
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--config` | `-c` | [lookup below the root](#root-and-configuration-file) | Configuration file. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Folder below which the configuration file is looked up and against which its paths resolve. |
| `--agent` | `-a` | all enabled agents | Generate only one configured agent output. |
| `--dry-run` | | `false` | Show output targets without writing files. |
| `--plan` | | `false` | With `--dry-run`, report structured selections, cumulative-file drift and budgets. |
| `--ignore-budget` | | `false` | Skip generated-target and cumulative-chain budget failures. |

One output file is written per enabled agent and, without an agent filter, the standalone rule index when one is configured, from the sources declared in the configuration file, whose paths all resolve against the root. See [Configuration](configuration.md) for the full schema.

The planned state of each target is reported by the command `eutaxis generate --dry-run --plan`. For a changed target, the added and removed line counts are reported, and the complete generated file is not printed. The report also gives every generated-target and cumulative-chain byte budget. For each declaration source used by a selected output, the report first gives the module, composition manifest, artifact mechanism, scope, target, candidate digest and ordered final-effective record identifiers. The target plan is produced from the same candidate bytes. The last line is `[COMMAND  ] complete`; when a plan fails, `[COMMAND  ] failed` is written to standard error, and no certified selection is reported for the failed resolution.

A label line that violates the [label grammar](concepts.md#rule-blocks) defines no rule, so that line is omitted from the rule index. Each such line of a declared module is reported on standard error, with its file, its line and the violated part of the grammar. Under the configuration key `strict_rule_labels: true`, the command fails on a rejected line before any file is written.

Exit statuses:

- `0` -- all agent files were generated, or, under `--dry-run`, would be generated.
- `1` -- a generated target or cumulative instruction chain exceeds its budget, a label line is rejected under `strict_rule_labels`, or a configured declaration corpus or semantic resolution is invalid.
- `2` -- the configuration file, context or a declared source cannot be read or used.

---

### `check`

Check whether generated instruction files match the current source modules.

```sh
eutaxis check [-c <config-file>] [--root <folder>]
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--config` | `-c` | [lookup below the root](#root-and-configuration-file) | Configuration file. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Folder below which the configuration file is looked up and against which its paths resolve. |
| `--agent` | `-a` | all enabled agents | Check only one configured agent output. |
| `--diff` | | `false` | Print unified diffs for stale outputs. |
| `--ignore-budget` | | `false` | Report budget overruns without making them fail the check. |

For each declaration source used by a selected output, the same candidate digest and ordered final-effective records are reported as by `generate --dry-run --plan`. Both output rows and declaration sources are restricted by the filter `--agent`. The last line records command completion independently of the check verdict: stale or over-budget outputs still end with `[COMMAND  ] complete` and exit with status `1`, because the comparison completed. On a resolution or operational failure, `[COMMAND  ] failed` is written, and no certified selection is reported for the failed resolution.

Exit status `0` means all selected outputs are current and within budget. Without an agent filter, the selected outputs include the standalone rule index. Exit status `1` means that an output differs from its generated content, exceeds a configured budget, fails strict label validation, or has an invalid configured declaration resolution. Status `2` means configuration, context, source access or another operation prevented the check from completing. Rejected label lines are reported in the same form as by `generate`.

---

### `list`

List configured outputs, source files, and resolved targets.

```sh
eutaxis list [-c <config-file>] [--root <folder>]
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--config` | `-c` | [lookup below the root](#root-and-configuration-file) | Configuration file. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Folder below which the configuration file is looked up and against which its paths resolve. |

---

### `scan`

Compare instruction files on disk against the files registered in the configuration.

```sh
eutaxis scan [-c <config-file>] [--root <folder>] [--dir <folder>]
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--config` | `-c` | [lookup below the root](#root-and-configuration-file) | Configuration file. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Folder below which the configuration file is looked up and against which its paths resolve. |
| `--dir` | | folders of the registered files | Folder walked for instruction files. |
| `--register` | | `false` | Print a YAML snippet registering any unregistered files. |

Three groups are reported: registered-and-present, unregistered-and-present, and registered-but-missing. Files whose frontmatter sets `enabled: false` are excluded from the unregistered report. Under `--register`, a paste-ready snippet is printed to stdout; the on-disk configuration is never rewritten.

Exit statuses:

- `0` -- no drift: every registered file is present and every present file is registered (or opted out).
- `1` -- drift detected, or a discovered file has malformed frontmatter.

---

### `skills`

The task modules registered in the configuration are compiled into Agent Skill artifacts by the command `skills`. ^skills-command

Each task module supplies a Markdown source or an authenticated rule-set Skill. Markdown frontmatter must satisfy the source schema. Sources with a silent failure mode must also declare `required-visibility`.

```sh
eutaxis skills list [-c <config-file>] [--root <folder>]
eutaxis skills show <name> [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent claude|codex]
eutaxis skills install <name|all> [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent <agent>] [--scope user|project] [--force]
eutaxis skills uninstall <name> [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent <agent>] [--scope user|project] [--force]
eutaxis skills diff [<name>] [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent <agent>] [--scope user|project]
eutaxis skills sync [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent <agent>] [--scope user|project] [--apply]
eutaxis skills budget [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent claude|codex]
eutaxis skills loading-unit list [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent claude|codex]
eutaxis skills loading-unit show <name> [-c <config-file>] [--root <folder>] [--target-project <folder>] [--agent claude|codex]
```

A `skills` subcommand is governed by two folders. The [root](#root-and-configuration-file) holds the configuration file and the Skill sources, whose paths resolve against it. The target project receives the project-scope artifacts, and its path is the value substituted for `{{ project_root }}`. The target project is the root, unless another folder is named by the target-project option `--target-project`. Project-scope Skills can therefore be installed into several projects from one configuration file.

| Subcommand | Use it to |
|------------|-----------|
| `list` | List Skill sources registered in the configuration, with invocation routes and failure-mode tags. |
| `show` | Render and print one Skill artifact for one adapter, without writing to disk. |
| `install` | Install one Skill artifact (by name) or all artifacts (`all`) into the selected adapter and scope. |
| `uninstall` | Remove one installed Skill artifact from the selected adapter and scope. |
| `diff` | Show drift between rendered output and installed artifacts. |
| `sync` | Preview or apply the complete configured Skill set and remove retired artifacts recorded for this configuration. |
| `budget` | Measure every rendered entrypoint and declared loading unit against its configured byte limit. |
| `loading-unit list` | List each loading unit with its measured size and publication owner. |
| `loading-unit show` | Report one loading unit's exact files, generated manifests and closure digest. |

The failure-mode gate ([failure-mode-as-source-field](../adr/failure-mode-as-source-field.md)) applies at render time: two artifacts are refused: a `model-invoked` artifact from a silent-failure source, and a `user-invoked` artifact whose `required-visibility` is `pre-invocation`. These checks cannot be bypassed with `--force`. A silent source passes both checks when it declares a non-blank `model-activation-reason` and its `invocation` includes `model` ([model-activation-of-silent-sources](../adr/model-activation-of-silent-sources.md)).

A source whose frontmatter declares `disclosure: progressive` compiles to a [split Skill](concepts.md#progressive-disclosure): an index in `SKILL.md` and one file per rule under `rules/`. The rule files are handled by the commands `show`, `install` and `diff` together with the other files of the artifact.

Support files are generated inside the owner Skill through the field `publish_to`. The published route manifests are linked from the owner entrypoint. Each route manifest then links its ordered batch manifests and the deduplicated file closure. The selected content files are covered by the closure digest, after the generated ownership-marker values are removed. The generated index and manifests are covered by a separate owner-artifact hash.

The relative links of each emitted file are rewritten by the compiler, as described in [Links between modules](concepts.md#links-between-modules). Each relative link whose target does not exist is reported on standard error, with its source file and its line, by the commands `show`, `install`, `diff` and `sync`.

Without the option `--apply`, the command `sync` only previews its plan. During preview, every configured artifact is rendered, and populated targets that lack an Eutaxis ownership marker are rejected.

With `--apply`, the plan is applied under these rules:

- every configured Skill is installed first;
- every name recorded by another configuration is protected from removal;
- a marked artifact is removed only when its name was contained in the preceding record of this configuration;
- the resulting set is recorded for the configuration, adapter, and deployment target after all writes and removals succeed;
- every unmarked directory is left unchanged.

The configuration record is written by each successful run of `sync --apply`. For project scope, the resolved target project is recorded. Therefore, one configuration can manage each project independently. The configuration record does not include artifacts installed by other configurations. When the install registry or the sync manifest is corrupted, the plan is blocked before any write. The Skill directories, install registry and sync manifest form one failure-atomic set. If any write fails, every directory and the two state files are restored. Correct the cause and run the same command again.

Exit statuses of `diff`:

- `0` -- every artifact matches its render.
- `1` -- at least one artifact differs from its render: a file is outdated, edited by hand or missing, or a file of a deleted rule remains on disk.

Exit statuses of `budget` and `loading-unit`:

- `0` -- every entrypoint and loading unit exists and fits within its limit.
- `1` -- a limit is exceeded.
- `2` -- a loading unit names an unknown module or rule, or a source cannot be rendered.

---

### `rule`
^rule-command

Print one labeled block of an instruction module, or one part of that block. The same consumer label grammar is used by Markdown and structured records. The complete selected content is printed in each result.

```sh
eutaxis rule show <label> [--part <key>] [--module <name>] [-c <config-file>] [--root <folder>]
eutaxis rule show <label> [--part <key>] [--module <name>] [--skills-dir <dir> | --agent <agent>]
eutaxis rule list [--module <name> | --loading-unit <name>] [-c <config-file>] [--root <folder>]
eutaxis rule list [--module <name> | --loading-unit <name>] [--skills-dir <dir> | --agent <agent>]
```

| Subcommand | Use it to |
|------------|-----------|
| `show` | Print one rule, or the parts selected by `--part`, after a location line: heading path, file and line range. |
| `list` | Print the label, the module and the first ✓ line of every rule. A label-shaped line is reported on standard error when its label violates the grammar. |

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--part` | `-p` | whole rule | Key of the part to print, from the part keys listed below. |
| `--module` | `-m` | all modules | Module or Skill that holds the rule. Required when several modules define the label. |
| `--loading-unit` | | none | Loading unit whose rules are listed. The rules of each task are read from `rule_index_source` when set and from `path` otherwise. Requires `--config` or `--root` and cannot be combined with another source or module filter. |
| `--config` | `-c` | none | Configuration file whose modules are read: `common_sources`, agent `sources` and `task_modules`. Structured sources are resolved through their authenticated acquisition lock. When a Markdown entry limits its scope, only admitted rules enter the catalog. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) with `--config` | Folder below which the configuration file is looked up and against which its paths resolve. When only this option is given, the authored modules of that configuration file are read. |
| `--skills-dir` | | none | Directory whose eutaxis-owned Skills are read. |
| `--agent` | `-a` | `claude` | Adapter whose user-scope skill directory is read when none of `--config`, `--root` and `--skills-dir` is given. |

The part keys select the statements, the lead or the fields of a rule:

- `valid` and `invalid` select the ✓ and the ✗ statements, and `lead` selects the text before the first statement;
- `why` selects every field whose title opens on "Why", such as `*Why.*` or `*Why the tiers.*`;
- `exception` selects `*Exception.*`, `*Exceptions.*` and `*Exception*:`, and `note` selects `*Note.*` and `*Notes.*`;
- `how-to-apply` selects `*How to apply.*`;
- `test`, `key`, `scope`, `warning` and `relation` each select the field of that name, its plural, and any title opening on that word, such as `*Relation to the neighbouring rules.*`;
- the slug of any other title selects that field, as `precedence-among-the-three-enumeration-rules` selects `*Precedence among the three enumeration rules.*`.

The default source is the deployed Skills, so the query can run from any working directory. Always-on modules compile into the cumulative instruction file, so their rules are absent from the Skills and must be read with `--config` or `--root`.

To print the exception clause of one rule, run this command:

```sh
eutaxis rule show warnings-have-a-zero-baseline --part exception --root .
```

```text
verification > Verification > warnings-have-a-zero-baseline [exception] (<root>/declarations/verification.yaml)

*Exception.* Two constructions keep a non-zero count without failing:
...
```

Exit statuses:

- `0` -- the rule, the part or the listing was printed.
- `2` -- the label is unknown or ambiguous, the rule lacks the part, or the source cannot be read. The alternatives are listed in the message: the close labels, the modules or the parts of the rule.

---

### `declarations`

The `declarations` command validates, locks and resolves canonical declaration corpora.

| Subcommand | Use it to |
|------------|-----------|
| `check` | Validate a manifest-defined corpus and write a Static Analysis Results Interchange Format (SARIF) report. |
| `lock` | Generate, compare or create a canonical acquisition lock. |
| `explain` | Resolve a composition manifest and write canonical JavaScript Object Notation (JSON) that explains the result. |

The log of the subcommand `check` is written on standard output in the [findings profile of Elenchos](https://github.com/esther-poniatowski/elenchos/blob/main/docs/profile.md), so that Elenchos can gate a repository on that log. The log holds one run of the driver `eutaxis`, which lists every rule of the catalogue `eutaxis.declarations.findings` with its level. Each defect of the corpus is one result. Its resource is the declaration file, relative to the workspace, and its locus is the JSON Pointer of the offending value, such as `path:declarations/rule.yaml#/relations/0/target`. A defect of the acquisition contract names the manifest. The check stops at its first defect, so a log that holds a result declares a failed invocation, whose notification states why the analysis stopped. For an operational failure, such as an unreadable source, a notification is added and no result.

Three outcomes are distinguished by the exit status:

- `0` -- a log without result is written.
- `1` -- a log is written, and its result is the first defect of the corpus.
- `2` -- a log is written, and its invocation names an operational failure; no log is written when standard output cannot be written.

The `explain` subcommand requires an acquisition manifest, its matching lock and the identifier of a composition manifest. The manifest and lock paths resolve from the current folder and must remain inside the selected root. The context option `--context` may be repeated. At each occurrence, one typed facet must be given as `KEY=JSON_VALUE`. Therefore, quotation marks remain necessary around a JSON string value.

```sh
eutaxis declarations explain \
  --manifest declarations/acquisition.yaml \
  --lock declarations/acquisition.lock.json \
  --manifest-id oikos/global-agent-instructions \
  --context context.available=true \
  --context 'task.kind="programming"'
```

Four outcomes are distinguished by the output and the exit status:

- `0` -- a query packet is written, and its completion field is `complete`.
- `1` -- the declarations are invalid or cannot be resolved. When the resolution itself fails, a distinct diagnostic is written, and its completion field is `failed`; for any other defect, only a message on standard error is written. The diagnostic contains the failure code, portable source coordinates and every resolver event produced before the failure.
- `2` -- the command input is invalid.
- `3` -- the acquisition boundary is unavailable, the authority is invalidated, or the cleanup or the output failed.

---

### `validate` (stub)

Validate prompt family layouts and configuration files.

```sh
eutaxis validate <paths...>
```

| Argument | Description |
|----------|-------------|
| `paths` | One or more files or directories to validate. |

**Status:** not yet implemented. A notice is printed, and the command exits with status 0.

---

### `init`

Scaffold a prompt-composition structure into a target project.

```sh
eutaxis init --template codex-project --root <folder>
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Project folder that receives the scaffold. |
| `--template` | | `codex-project` | Template directory under `eutaxis/data/templates`. |
| `--force` | | `false` | Overwrite existing scaffold files. |

Tracked starter files are copied from the selected template into the root, including the configuration file `eutaxis.yml`, whose first key is `_schema: eutaxis:configuration@2`. A scaffold file can hold edits, so an existing file is overwritten only under `--force`; without it, the command stops with status `2` and names the file.

---

### `ops clean-memory`

Delete the agent memory files of a project.

```sh
eutaxis ops clean-memory --agent claude|codex|all [--root <folder>] [--all] [--backup] [--dry-run] [--yes]
```

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--agent` | `-a` | required | Agent whose memory is deleted. |
| `--root` | `-r` | [resolved root](#root-and-configuration-file) | Project whose agent memory is deleted. |
| `--all` | | `false` | Delete the memory of every Claude project. |
| `--backup` | | `false` | Copy each memory folder to a timestamped sibling first. |
| `--dry-run` | | `false` | List the files without deleting them. |
| `--yes` | | `false` | Answer the confirmation in advance. |

The memory files lie outside the outputs of Eutaxis, so they are listed and [a confirmation is requested](#files-and-confirmations) on a terminal. To delete the files, a script or an agent must pass `--yes`.
