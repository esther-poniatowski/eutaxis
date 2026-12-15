---
tags: []
aliases:
  - "Hosted sessions: instruction delivery without a filesystem substrate"
index: "[Open architectural questions](_index.md)"
---

# Hosted sessions: instruction delivery without a filesystem substrate

**Severity.** Medium-high. **Phase-blocking.** None for the filesystem adapters; blocking for any claim of coverage across Claude surfaces. **Origin.** Observed divergence in a Claude Cowork session on 2026-08-31, where a compiled rule set present on the machine had no effect on the hosted agent.

## Question

Both target surfaces the compiler currently writes to are filesystem substrates: the cumulative instruction file (`CLAUDE.md`, `AGENTS.md`) and the per-adapter Agent Skills directory (`~/.claude/skills/`, `~/.agents/skills/`). A third class of surface exists and is not modelled. Hosted sessions — Cowork, the claude.ai chat surface, and any cloud-executed session — run in an ephemeral container that reads neither substrate, even when the session is linked to the user's machine and can reach its files on request. Linkage grants file access; it does not grant instruction loading.

The delivery primitive differs in kind, not merely in path. On a filesystem substrate the compiler writes a file and owns it, which is what makes the ownership marker and the drift scanner meaningful. On a hosted surface the artifact must be deposited into an account-scoped store — the preferences field for always-on content, the account skill library or an installed plugin for on-demand content — through an interface the compiler cannot write to. The compiler can emit; it cannot install; and having no read path back to the deployed copy, it cannot scan for drift either.

The failure is silent in the strong sense. The rule set is present on disk, `eutaxis scan` reports no drift, and the hosted agent nevertheless operates without it. No error surfaces at any point, because nothing in the pipeline is broken: the artifact simply never reaches the surface that needed it.

## Current state

The observed instance is precise enough to serve as a test case. A Cowork session produced a structured document with numbered section headings, violating the rule `no-decorative-numbering` of `instructions/rules/prose-structures.md` in the consuming oikos repository. That rule set is compiled to `~/.claude/skills/prose-structures/` and is therefore binding under Claude Code. The hosted session's skill inventory contained only built-in and plugin-provided skills. The always-on layer was partially present, the account preferences field carrying a hand-maintained paraphrase of `instructions/context/user-profile.md`; the on-demand layer was absent entirely. The divergence between the two layers was itself undetectable from inside the session.

The vendor surface admits custom skills as a ZIP archive whose folder name matches the skill name, deposited under *Customize → Skills*, private to the account, and available thereafter in chat, in Cowork, in Claude Code, and through the code-execution tool. Plugins bundle several skills and install as a unit. No programmatic write path to an individual account's skill library appears in the vendor documentation; the platform Skills API addresses API workspaces rather than the consumer library, so delivery terminates at a manual upload regardless of how much of the pipeline is automated.

Envelope cost is a second-order constraint that the hosted surface makes first-order. A triggered skill loads in full, and `prose-writing-style/SKILL.md` currently measures 52 KB. A hosted session already carries session instructions, connector inventories, and plugin skill descriptions in its baseline context, so a rule set that is merely large on a local surface becomes expensive on a hosted one.

## Architectural components that depend on this

- The target model, which currently equates a target with a filesystem path. An account-scoped, upload-delivered target has no path, a human step in its delivery chain, and no read-back.
- The dual-ownership marker ([dual-ownership-marker](../adr/dual-ownership-marker.md)) and the drift scanner, both of which assume the deployed artifact is readable.
- The fidelity grades in [same-source-not-same-behaviour](../adr/same-source-not-same-behaviour.md). A hosted surface warrants its own grade: preferences are injected verbatim into every session, whereas skills are selected by description match, so the same source yields unconditional enforcement on one layer and conditional enforcement on the other.
- [silent-failure-rules-as-always-on](../adr/silent-failure-rules-as-always-on.md). The reasoning that keeps silent-failure rules out of on-demand skills applies with more force here, since the hosted on-demand layer requires a deposit the user may not have performed.
- [coherent-rule-set-packaging](../adr/coherent-rule-set-packaging.md), which makes one coherent rule set the unit of a source file, and therefore the unit of one archive in a staged export.
- [substrate-volatility-tracking](substrate-volatility-tracking.md), which gains a third substrate whose contract is documented in support articles rather than in developer documentation, and is therefore the most volatile of the three.

## Candidate resolution

The defensible position is **emit, do not install**. A hosted-surface target renders a staging directory rather than writing to a live location: the preferences text derived from the always-on sources, one ZIP archive per rule set mirroring the compiled skill directory, and a single plugin bundle aggregating the same set. The user performs one deposit per release; the compiler remains the only author of the content.

Drift detection is then reformulated as reproducibility rather than comparison. A manifest recording the `x-eutaxis-owned` digest of every emitted artifact allows the staged export to be regenerated and compared against the manifest of the last deposited release, which establishes what changed since the deposit even though the deposited copy cannot be read back. What it cannot establish is whether the deposit actually occurred; that gap is irreducible without a read path, and should be recorded as such rather than papered over with an assumption.

Choosing between the two on-demand vehicles is a trade between operation count and granularity. A plugin collapses many manual uploads into one installation and versions cleanly, at the cost of the per-skill enable and disable toggles the account library exposes. The leaning is a plugin for the stable bulk of the rule set, with per-skill upload reserved for modules under active revision.

One constraint follows directly and should be recorded wherever the always-on classification is documented: on a hosted surface, no rule whose failure mode is silent may depend on skill triggering. Conditional selection is not a delivery guarantee, so such rules belong in the preferences text even at the cost of duplicating content that the filesystem adapters ship as a skill.

## Decision required before

No release of the filesystem adapters is blocked. The question must be resolved before the framework asserts that a compiled rule set governs a user's Claude surfaces generally, since that claim is currently false for every hosted session, and false in a way no existing check detects.
