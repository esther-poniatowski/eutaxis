---
tags: []
aliases:
  - Model activation of silent sources
index: "[Architecture decisions](_index.md)"
---

# Model activation of silent sources

## Status

Accepted. Amends three passages of [failure-mode-as-source-field](failure-mode-as-source-field.md): the `pre-invocation` value of the required-visibility refinement, the compiler-side enforcement, and the statement that the enforcement is unconditional. Amends five passages of [silent-failure-rules-as-always-on](silent-failure-rules-as-always-on.md): principles 1 and 2, the decision criterion, the paragraph on user-invoked procedure Skills, the placement table of the rationale, and the consequence that keeps rules needed before activation in the always-on body.

## Context

The [failure-mode-as-source-field](failure-mode-as-source-field.md) decision refuses two placements of a `silent` source. The first refusal keeps the source out of every Skill whose `invocation` includes `model`. The second refusal keeps a source with `required-visibility: pre-invocation` out of every Skill, under every value of `invocation`. That decision states the enforcement as unconditional and provides no override.

A source that both refusals exclude stays in the always-on instruction file. Every byte of that file occupies context on every turn, and the generated-target budget of an agent can cap the size of the file.

The Agent Skills standard keeps the name and the description of every Skill whose `invocation` includes `model` in context on every turn. Therefore, a description that names each operation governed by the rules of a Skill is in context before any invocation. The description does not guarantee that the model invokes the Skill before the first of those operations.

The first source that needs the opt-in belongs to oikos. Its owner decided to move the Zotero rules of oikos from a YAML rule set of the always-on file into the Markdown source of its Zotero procedure. After the move, that source declares `required-visibility: pre-invocation` and ships in a Skill whose `invocation` includes `model` and `user`.

## Decision

A `silent` Markdown source may declare `model-activation-reason`. The value is a non-blank string: it contains at least one character other than whitespace. The reason states why the author of the source accepts model-judgment activation.

- **Admission.** With a valid field, the compiler admits the source in a Skill whose `invocation` includes `model`, for `required-visibility: pre-action` and `pre-invocation` alike.
- **Model route required.** The compiler refuses the field when `invocation` lacks `model`.
- **Invalid declarations.** The compiler refuses the field on a `visible` source, and it refuses a blank reason.
- **Classification unchanged.** The source stays `silent`, and its `required-visibility` keeps its value for audit.
- **Default unchanged.** A source without the field remains subject to both refusals of [failure-mode-as-source-field](failure-mode-as-source-field.md).
- **Markdown sources only.** The [YAML declaration schema](yaml-declaration-schema.md) has no opt-in field. Both refusals apply to every silent rule of a declared rule set.

**Author obligation.** The author of an opted-in source writes a Skill description that names each operation governed by the rules of the source.

## Discarded alternatives

- **Remove the refusals.** Rejected: every silent source would lose the visibility guarantee, including each source whose author never chose to waive it, and a reviewer could not distinguish an accepted placement from a misplaced source.
- **Admit `pre-action` sources only.** Rejected: a `pre-action` source already ships in a user-invoked Skill. A `pre-invocation` source, such as the Zotero procedure of oikos, would stay in the always-on file.
- **A `--force` override on the command line.** Rejected: the override would apply to every source of one run, and no source would record that its author accepted the risk.
- **Opt-in in the consumer configuration.** Rejected: the consumer configuration would hold the opt-in apart from the classification of the source. [failure-mode-as-source-field](failure-mode-as-source-field.md) rejects such a second source of truth for the classification itself. This alternative wins when several consumers deploy one source to hosts on which different tools can perform the governed operations.
- **Flag without a reason (`accepted: true`).** Rejected: a flag records that the author accepts the risk but not why, and its value `false` adds a state with no effect.

## Rationale

The opt-in keeps both refusals as the default for every source that omits the field. Each waiver sits in the frontmatter of the source, beside the classification, where the audit recoverability of [failure-mode-as-source-field](failure-mode-as-source-field.md) already places the classification. A reviewer reads the reason there.

A `pre-invocation` rule decides whether the procedure of the Skill applies. A user-only Skill loads its body only after the user decides to invoke it. That load comes too late for such a rule. The description of a Skill whose `invocation` includes `model` is in context before that decision. Therefore, a description that names the governed operations gives the model a cue before the decision, and the opt-in admits `pre-invocation` sources on that ground.

The field changes no placement in a user-only Skill. Such a Skill already admits a `pre-action` source, and it cannot load a `pre-invocation` rule in time. Therefore, the compiler refuses the field there instead of ignoring it.

## Consequences

- `CommandSource` and `SkillPlacementCandidate` gain `model_activation_reason`, and the Markdown loader reads the field from the frontmatter. A non-string value fails at load time with `CommandRenderError`. Each other invalid declaration fails at render time with `FailureModeError`.
- The refusal messages name `model-activation-reason` as a remedy for a Markdown source.
- `eutaxis skills list` prints `model activation accepted` for each source that declares the field. The marker reports the declaration and runs no placement check.
- The reason stays in the source. The rendered `SKILL.md` omits it.
- The compiler cannot check the author obligation. The reason records the judgment of the author for review.
- An opted-in rule loads on explicit user invocation, or when the model matches a task against the Skill description. A task that the description does not name can perform a governed operation before the rule loads. The author accepts that risk by declaring the reason, and every consumer of the source inherits the waiver.
- A declared rule set that needs the opt-in requires a further decision to extend the YAML declaration schema.
- The [source schema](../guide/concepts.md#source-schema-for-task_modules) lists the field, and the failure-mode gate of the guide states the opt-in.
