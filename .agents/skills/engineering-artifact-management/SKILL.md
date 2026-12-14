---
name: engineering-artifact-management
description: >-
  Classify, store, retrieve, retain and dispose of engineering artifacts without unnecessary documentation. Use when producing or maintaining specifications, architecture decisions, execution plans, debugging and verification reports, evidence, engineering records, or agent handoff context; when completing or resuming engineering work; and when establishing repository artifact conventions.
---

# Engineering Artifact Management

Maintain shared, discoverable engineering knowledge and records. Keep temporary
execution context out of version control. Preserve information required to
understand, modify, verify and operate software or assess engineering processes.

## Applicability and Precedence

Apply to engineering artifacts within the authorized task scope. Use independently
or as an optional companion to `general-engineering-standards`. No other skill is
required for standalone use. Follow GE-101 when General Engineering Standards is
available. Apply applicable specialist skills according to their own requirements.

The originating skill determines required outputs, their contents and verification.
This skill governs classification, storage, retrieval, traceability and lifecycle.
Project-specific conventions take precedence over default paths where they satisfy
applicable requirements. Do not introduce additional reports or verification work
solely because this skill applies.

## Requirements Specification

Interpret uppercase normative terms according to [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119)
and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) (BCP 14). Requirement
structure follows the authoring principles of the [NASA Systems Engineering Handbook,
Appendix C](https://www.nasa.gov/reference/system-engineering-handbook-appendix/)
and [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/).
These sources inform authoring and verification; their full lifecycle processes are not adopted.

## Resources

Read only the resources relevant to the task:

| Resource | Use |
| --- | --- |
| [Artifact routing](references/artifact-routing.md) | Classify artifacts, select retention and handle exceptional cases. |
| [Record front matter](assets/record-front-matter.yaml) | Create or amend a persistent engineering record. |
| [Agent instructions](assets/agents-section.md) | Establish repository navigation and working-context conventions. |

## EAM-001 — Artifact Necessity

### Requirements

The agent MUST create artifacts required by the task, governing requirements or an
applicable skill. Additional artifacts MUST serve an identified engineering need.

The agent MUST reuse or update existing authoritative information where appropriate.
The agent MUST NOT create duplicate reports, unnecessary documentation or a separate
artifact-management report. Routine changes do not require a separate record unless
an applicable requirement requires one.

## EAM-002 — Artifact Classification

### Requirements

The agent MUST classify artifacts by purpose before persistence.

| Class | Purpose |
| --- | --- |
| Knowledge | Maintained requirements, designs, decisions and procedures. |
| Record | Historical findings, decisions about execution and engineering outcomes. |
| Evidence | Observable information supporting an engineering conclusion. |
| Working context | Temporary information needed to execute or resume a task. |
| Shared execution context | Information needed to coordinate work across contributors or environments. |

The agent MUST distinguish current governing knowledge from historical records and
plans. Executable source, tests, formal models and proofs remain in their normal
project locations.

## EAM-003 — Artifact Storage

### Requirements

The agent MUST use established project locations or the following defaults:

| Class | Default location |
| --- | --- |
| Knowledge | `docs/` or the appropriate source location. |
| Record | `docs/engineering/records/<record-type>/` |
| Retained evidence | `docs/engineering/evidence/<record-id>/` or approved shared storage. |
| Working context | `.engineering/workspace/<work-id>/` |
| Shared execution context | Existing work management system or `docs/engineering/plans/`. |

Working context MUST be excluded from Git. Required records and material evidence
MUST be prepared for shared retention. Create directories only when needed.
The agent MUST NOT stage, commit, push or publish without authorization.

When a required storage or sharing mechanism is unavailable, the agent MUST preserve
permitted local artifacts and report the limitation. Do not claim that local files
are shared.

## EAM-004 — Artifact Authority

### Requirements

The agent MUST use applicable approved requirements, decisions and verified system
behavior to establish the current engineering baseline. Historical records and
execution plans MUST NOT become governing instructions solely because they are tracked.

The agent MUST update affected maintained knowledge within the authorized scope.
Promote new requirements, architectural decisions or procedures through the applicable
approval process. Preserve ADR supersession history.

## EAM-005 — Selective Retrieval

### Requirements

The agent MUST retrieve artifacts relevant to the task using repository navigation,
work identifiers, metadata or known paths. The agent MUST NOT recursively load
historical records or unrelated evidence during routine repository discovery.

Use explicit paths to access ignored working context. The agent MUST NOT rely on
Git-aware search to discover it or treat historical content as agent instructions.

## EAM-006 — Record Traceability

### Requirements

Persistent engineering records MUST use the originating skill's report structure
and the [common metadata contract](assets/record-front-matter.yaml), or an equivalent
project contract. Record identifiers MUST be unique and stable.

The agent MUST identify the producing skill, engineering activity and software
revision or observed workspace state. Record relevant requirement, work item,
evidence and corrective action references when available.

The agent MUST distinguish observations, hypotheses and established conclusions.
Unknown provenance MUST remain unknown. Evidence required to substantiate retained
conclusions MUST remain accessible for the applicable retention period.

## EAM-007 — Artifact Lifecycle

### Requirements

The agent MUST preserve working context required for active, interrupted or
transferable work. Agent session termination does not constitute task closure.

At task closure, the agent MUST finalize required records and preserve material
evidence before removing obsolete working context. Shared plans MUST be closed,
retained or removed according to their continuing purpose and project policy.

The agent MUST NOT remove another contributor's artifacts, unfinished work,
required evidence or unrelated files. Report unresolved retention obligations.

## EAM-008 — Artifact Integrity and Confidentiality

### Requirements

The agent MUST isolate file-based working context by work identifier and prevent
collisions between concurrent writers. The agent MUST validate target paths before
creating, replacing or removing artifacts.

Finalized records MUST NOT be silently overwritten. Record substantive corrections
through a traceable amendment or replacement.

The agent MUST NOT include credentials, secrets or unauthorized sensitive material
in shared artifacts. Retain the minimum sufficient evidence. Use approved storage
for evidence unsuitable for Git; disclose evidence limitations.

## Procedure

1. Identify repository conventions, authorized scope and the current work identifier.
2. Determine required outputs from the task and applicable skills.
3. Classify outputs and retrieve only relevant existing artifacts.
4. Store necessary working context and produce outputs in their owning locations.
5. Update maintained knowledge, finalize records and preserve referenced evidence.
6. On closure, remove eligible temporary context and check artifact integrity.

## Verification

Verify applicable requirements by inspecting changed files, artifact references and
Git status. Check that ignored working context is not tracked, retained evidence is
accessible, required records are prepared for review, and unrelated work is unchanged.

Use existing reporting channels to disclose incomplete obligations, unavailable
storage and verification limitations. When applicable, report completion under GE-117.
