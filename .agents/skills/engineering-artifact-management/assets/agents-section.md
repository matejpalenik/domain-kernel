## Engineering Artifacts

When installed and applicable, use `engineering-artifact-management` to govern
the classification, storage, retrieval, retention and disposal of engineering
artifacts. The originating skill defines required outputs.

- `docs/`: Maintained engineering knowledge and architectural decisions.
- `docs/engineering/records/`: Shared historical engineering records.
- `docs/engineering/evidence/`: Selected retained evidence.
- `docs/engineering/plans/`: Shared execution context when required.
- `.engineering/workspace/<work-id>/`: Git-ignored temporary working context.

Retrieve historical records and evidence only when relevant to the assigned task.
Do not recursively load them during routine repository discovery. Historical records
and plans do not establish current engineering requirements.

Use explicit paths to access ignored working context. Preserve context required for
active, interrupted or transferable work. On task closure, finalize required records,
preserve material evidence and remove only obsolete context owned by the task.

Do not commit temporary context, duplicate existing reports, or publish artifacts
without authorization. Report unresolved artifact and evidence obligations through
the existing completion channel.
