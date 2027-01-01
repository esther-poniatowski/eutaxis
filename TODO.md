# TODO

This file guides work on Eutaxis. Open entries state unfinished tasks. Completed entries link to the corresponding documentation.

## Recently shipped

The following work is complete.

- [x] [Log of `eutaxis declarations check` in the findings profile of Elenchos](docs/guide/cli-reference.md#declarations), with loci built from key paths.
- [x] [Config-driven Skills compilation](docs/guide/usage.md#author-on-demand-rule-sets-as-skills) (`eutaxis skills` sub-app).
- [x] [Source-schema fields and compiler gate](docs/adr/failure-mode-as-source-field.md) (`invocation`, `failure-mode`, `required-visibility`); closes [silent-failure-classification](docs/open-questions/silent-failure-classification.md).
- [x] [Ownership-boundaries navigation ADR](docs/adr/instruction-file-ownership-boundaries.md); narrows [instruction-file-ownership](docs/open-questions/instruction-file-ownership.md) to the always-on partial-ownership case.
- [x] `task_modules_router_enabled` config flag; see [Configuration](docs/guide/configuration.md).
- [x] User-facing documentation rewrite ([README](README.md), [Concepts](docs/guide/concepts.md), [Usage](docs/guide/usage.md)).
- [x] [Clean-memory operation as a Skill](docs/adr/dual-ownership-marker.md) (`eutaxis commands install clean-memory` + `eutaxis ops clean-memory`).
- [x] [Rule query and progressive disclosure](docs/adr/rule-level-access-to-modules.md) (`eutaxis rule show|list`, `disclosure: progressive`).
- [x] [Loading-unit budgets](docs/guide/configuration.md#^skill-loading-budgets) for Skill entrypoints, read batches and complete activation routes.
- [x] [Skills command](docs/guide/cli-reference.md#^skills-command): previews changes, removes only recorded artifacts and recovers idempotently.
- [x] [Workspace-only Oikos pilot and first conversions](docs/internals/structured-declaration-system-plan.md): deploys the first structured Skills and verifies rollback.

## Priority

- [ ] **Complete the general external release path.** Follow the [release bundle checklist](docs/internals/structured-declaration-system-plan.md#^verify-capsules).
- [ ] Review the archived sources and decide which content to include, which can be deleted safely.
- [ ] Implement a functionality to cleanup config files. This involves:
  - detecting the configs in Codex (TOML) and Claude code (JSON) that violate the recommended patterns,
  - enforcing the recommended practices.
- [ ] **Ship a `regenerate-instructions` skill that wraps `eutaxis generate` as a slash command.** Surfaced in the README as a deferred item: the skill shape — a one-shot CLI invocation rather than a Markdown body — does not match the current `commands` subsystem, whose skill sources are authored as Markdown templates with optional shell-backed actions. Two routes: extend the subsystem with a CLI-invocation skill kind, or document the residual gap in the user-facing docs and accept that `eutaxis generate -c <config>` remains the direct entry point.
- [ ] **Promote a managed-region ownership ADR for the always-on regime when a real consumer surfaces.** Required to close the residual scope of [instruction-file-ownership](docs/open-questions/instruction-file-ownership.md) (delimited regions inside an otherwise hand-authored cumulative file). No current consumer; the candidate resolution (`<!-- eutaxis:begin name=... -->` / `<!-- eutaxis:end -->` delimiters with content-hash idempotency) is recorded in the open-question page and not yet ratified.

## Next steps

- [ ] **Replace the samples taken from dependents and consumers.** Replace in the code, the tests, the fixtures and the docstrings every sample taken from a tool that depends on Eutaxis or from a consumer. A sample counts even when it does not name that tool, since Vitruv sees only names. Phase 5 of the [tool boundaries handoff of Geonexus](https://github.com/esther-poniatowski/geonexus/blob/main/_handoff_tool-boundaries.md) defines the class.
- [ ] Check whether the list `admitted` of `tests/test_declarations.py` copies the values of `x-kind` that Ekphrasis owns.
- [ ] Regenerate the API docs in full, with the links to other projects that the build adds.
- [ ] **Give the test fixtures a neutral namespace.** The fixtures of `tests/test_declarations_check_cli.py` use the namespace `geonexus`, the name of a consumer of Eutaxis. Vitruv reports each such name as a dependency of Eutaxis on that consumer, since a tool must not name its consumers. Replace the namespace by a neutral name, then run `vitruv boundaries check --table dev-hub/vitruv.yml --workspace ~/Documents` from Oikos and confirm that it no longer reports Eutaxis for `geonexus`.
- [ ] **Take the error class of the registry checker from the rules of the log.** [The registry checker](src/eutaxis/declarations/registry_checker.py) gives each class of source error a value of `error-class` through `_SOURCE_ERROR_CLASSES`. [The findings of the log](src/eutaxis/declarations/findings.py) map the same classes to their rules through `_RULE_OF_CLASS`. Derive the value from `rule_of`, so that the two tables cannot diverge. The values of `error-class` stay those of [the contract of the registry checker](src/eutaxis/data/declarations/v1/declaration-registry.yaml); `tests/test_packaged_declaration_contract.py` checks them.
- [ ] **Regenerate the sample output of `eutaxis rule show`.** In the [rule command reference](docs/guide/cli-reference.md#^rule-command), the sample locates the rule at `<root>/declarations/verification.yaml`. For a structured source, [the rule catalog](src/eutaxis/rule_query/sources.py) gives the location `<declaration:<composition-manifest>>` instead. Run the documented command on a configuration whose structured sources resolve, then replace the sample by the actual output. The archived configurations under `tests/activation/results/` of Oikos are not suitable: two of them fail with the error `unknown-manifest`.
- [ ] **Decide whether one configuration may overwrite a Skill recorded by another.** When two configurations declare the same Skill name, [the synchronization plan](src/eutaxis/commands/synchronization.py) protects the Skill from removal by the other configuration, but not from overwriting. If overwriting is not intended, stop the plan with an error that names both configurations, and add a test. In both cases, state the decision in the [Skills command reference](docs/guide/cli-reference.md#^skills-command), which mentions only the protection from removal.
- [ ] Let a consumer repository, such as Geonexus, hold `decision` declarations. Validate them with `eutaxis declarations check` outside Oikos, and render a Markdown reading view of each, showing its drivers, its options, the assessment of each option and its verdict. Geonexus migrates its decision records once both work.
- [ ] Stabilize the prompt-family layout and starter templates
- [ ] Implement scaffold CLI command for prompt-composition projects
- [ ] Extend `generate` beyond plain concatenation
- [ ] Implement validate CLI command for prompt families
- [ ] Define family profiles and advisory diagnostics
- [ ] Add starter composition config templates
- [ ] Write tests for `generate`
- [ ] Write tests for CLI entry points

## Long term

- [ ] Review the design architecture.
- [ ] Complete the workflows and audit parts.
- [ ] Reassess physical rule-set boundaries after the structured-source pilot; split only when responsibilities or activation conditions compete.
- [ ] Create the templates for the notes types and audits.
- [ ] Write the workflow prompts.
- [ ] Design the registry files and utilities.
- [ ] Migrate the existing notes.
