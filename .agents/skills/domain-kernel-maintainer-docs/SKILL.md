---
name: domain-kernel-maintainer-docs
description: "Write or review Domain Kernel maintainer Markdown on GitHub, including architecture contracts, contributor guides and evidence. For website guides and the canonical notebook, follow their own authoring workflows."
---

# Domain Kernel maintainer documentation

Extend the [shared technical writing guidance](../general-engineering-standards/references/implementation.md#ge-119--technical-writing)
with the repository's [content ownership rules](../../../docs/documentation.md#content-ownership).
Use [engineering artifact management](../engineering-artifact-management/SKILL.md)
when deciding where to keep a design, decision or historical record.

## Choose the source readers should rely on

- [ARCHITECTURE.md](../../../ARCHITECTURE.md) explains the SDK, host responsibilities
  and cross-cutting decisions. Put detailed requirements in the
  [owning chapter](../../../docs/architecture/README.md) and link to it.
- Use the [glossary](../../../GLOSSARY.md) for vocabulary. Follow the
  [domain guidance](../../../docs/agents/domain.md) when terms or decisions change.
- Check implementation claims against the actual code and the tests in the
  [verification map](../domain-kernel-testing/references/verification-map.md).
  Label proposed behavior and simulated results where readers encounter them.
  If code and design differ, cite both and describe the consequence.
- Link to [website guides](../../../apps/docs/) for user tasks and the
  [notebook tour](../../../examples/notebooks/README.md) for a runnable journey.
  Public Python declarations supply the generated SDK reference.

## Explain a change to a new contributor

Use a concrete case from the architecture overview, such as a catalog entry
and a serialized part. Trace how manual authoring or document evidence leads
to review, then publication. Identify what the host supplies, what the SDK
checks and what it saves. Link to the relevant symbol and owning test with
branch-relative paths. Use explicit keyword arguments in SDK examples.

Give each Mermaid diagram one question. Label arrows with actions and explain
the outcome in nearby prose. See the [stale publication example](../../../docs/evidence/maintainer-documentation-research.md#why-publication-rejects-an-older-snapshot).
Check changed links and anchors. Preview changed diagrams on GitHub when available.
