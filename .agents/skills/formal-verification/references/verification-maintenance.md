# Verification Maintenance and Reporting

## FV-014 — Verification Reporting

### Requirements

Report each property independently using the following classifications.
The classification concerns the declared property and checked scope, not
an unrestricted assertion of software correctness.

| Result | Interpretation |
|---|---|
| VERIFIED | The selected formal method established the property within its stated semantics, scope, assumptions, and trust boundary. Required validity checks succeeded. |
| VIOLATED | Evidence establishes a counterexample to the property in the checked scope. Identify whether the result concerns a model, design, or implementation. |
| INCONCLUSIVE | A run was attempted but did not establish the property or its violation. Includes incomplete exploration, unknown solver results, unresolved obligations, or material validity concerns. |
| BLOCKED | A prerequisite prevents the required verification from being executed or interpreted. Identify the blocker. |
| NOT_RUN | The check was not executed. Identify the reason. |

- Identify the target, property, method, checked scope, revision,
  assumptions, bounds, result, and supporting evidence.
- Identify implementation correspondence separately when the checked
  artifact is not the implementation. State whether the link is a
  machine-checked proof, source-supported analysis, tested correspondence,
  or unestablished. Do not equate these levels of evidence.
- Report negative controls, feasibility checks, trust dependencies,
  omitted behavior, unresolved findings, and verification limitations
  where applicable.
- Report alternative testing separately from formal results. A passing
  test MUST NOT be assigned the VERIFIED classification for a formal
  property unless it constitutes the exhaustive, sound verification
  method for the stated scope.
- Provide a reproducible command or existing project entry point and
  evidence location. Report unavailable evidence explicitly.

Use the [verification report template](../assets/verification-report-template.md)
when no equivalent format exists. Omit inapplicable sections. A concise
report is sufficient for a narrow task.

## FV-015 — Verification Maintenance

**Applicability:** Existing formal verification artifacts that are reviewed,
modified, or relied upon after changes to the covered system.

### Requirements

- Identify the properties, covered source and contracts, assumptions,
  verification artifacts, toolchain, and last assessed revision.
- Inspect changes since the last assessment, including moved or renamed
  code, new writers, external contracts, configuration, and dependency
  changes relevant to the property. Include working-tree changes when
  the checked target is uncommitted.
- Classify each material change as preserving the correspondence,
  requiring a verification artifact update, or changing the intended
  guarantee. Require evidence for each classification. Treat missing
  evidence or an unknown prior revision as unresolved correspondence.
- Update artifacts from the authoritative requirement and actual execution
  semantics. Do not change a property to accommodate an unintended
  implementation defect.
- Re-run affected checks and applicable validity checks after material
  changes. Inspect the actual result. Record the updated correspondence
  separately from the property's result; a current model can reveal a
  defect, and a stale model can pass.
- Advance the recorded correspondence revision only after the mapping
  has been reassessed and its relevant limitations recorded. Advance a
  successful verification baseline only after the required verification
  succeeds. Do not update either baseline solely because a file changed.

### Reproducibility

For maintained checks, preserve the model or proof, relevant configuration,
coverage record, toolchain version, and executable verification command in
the project's established location. Prefer one existing or concise command
that executes the check. Preserve raw evidence in a suitable location;
commit large logs only when project requirements warrant it.

Use the project's existing verification coverage format or the
[coverage record template](../assets/coverage-record-template.md).
No separate persistent record is required for a one-off check when the
report conveys equivalent information. A new project-local skill, CI job,
or scheduled audit is optional and requires a justified need.

### Related Rules

- FV-005 — Verification Traceability
- FV-011 — Verification Validity and Sensitivity
- FV-013 — Evidence Integrity
