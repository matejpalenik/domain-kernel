# External Standards

## Scope

Apply this reference when selecting, implementing, modifying, or reviewing standardized protocols, formats, interfaces, security mechanisms, or engineering practices. Consult only the provisions relevant to the task.

## GE-118 — External Standards and Specifications

### Requirements

- Implementations MUST conform to the applicable requirements of adopted technical specifications, including applicable security updates and errata.
- Established, openly accessible standards SHOULD be preferred to proprietary alternatives when they satisfy project requirements. Select suitable, maintained implementations instead of writing new protocol, encoding, or cryptographic implementations without an identified requirement.
- Select standards according to applicability, maturity, security, compatibility, and project requirements. Use the revision supported by the project and its consumers. Prefer stable publications to drafts unless the project requires otherwise.
- Preserve the normative strength, applicability, and exceptions of each adopted provision. Report conflicts with project requirements or engineering rules before making incompatible changes.
- Do not migrate existing protocols, formats, or supported revisions without authorization. The existence of a specification does not require adopting its technology.

#### Adoption

| Adoption | Interpretation |
|---|---|
| Normative | Applicable provisions govern an adopted technology or contract. |
| Preferred | Use the standard when its applicability conditions are met, unless a justified alternative is selected. If adopted, its applicable provisions govern conformance. |
| Informative | Selected principles guide engineering decisions. The publication does not impose an independent compliance obligation. |

A reference does not establish a new obligation unless a requirement defines its adoption and scope. If a project requires behavior that conflicts with a binding protocol provision, resolve the conflict or report the incompatibility. Do not claim conformance to a specification whose mandatory provisions are not met. No certification, formal compliance matrix, additional review board, or SDLC artifact is required solely by this rule.

#### Authoritative Sources

When a decision depends on an external specification, consult the relevant provisions published by the responsible standards organization or maintainer. Check the revision, applicable updates, security guidance, and interoperability constraints. Consult the project's supported runtime and dependency documentation for implementation behavior.

Use the following routing table when relevant. The owning rules define the adopted requirements and preserve existing engineering defaults.

| Subject | Owning rules | Sources |
|---|---|---|
| UUIDs | GE-058; TS-030, TS-058; PY-09 | [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562), §§4, 5.7, 6, 8 |
| JSON, schemas, identifiers, timestamps | GE-075, GE-076; TS-075, TS-076; PY-35, PY-36, PY-47 | [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), [RFC 3986](https://www.rfc-editor.org/rfc/rfc3986), [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339), [JSON Schema](https://json-schema.org/specification) |
| HTTP, problem details, API descriptions | GE-037, GE-076, GE-079, GE-103; TS-079 | [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110), [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111), [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), [OpenAPI](https://spec.openapis.org/) |
| Events | GE-055, GE-056, GE-059, GE-064; TS-056, TS-059 | [CloudEvents 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) (wire `specversion` remains `1.0`); [AsyncAPI](https://www.asyncapi.com/docs/reference/specification/latest) where a description is required |
| Public software release versioning | GE-103; PY-31 | [SemVer 2.0.0](https://semver.org/spec/v2.0.0.html), [Python version specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/) for Python package metadata |
| Authentication and transport security | GE-080, GE-081, GE-112; TS-080 | [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html), [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725), [RFC 9325](https://www.rfc-editor.org/rfc/rfc9325) |
| Tracing | GE-111; TS-111 | [W3C Trace Context Level 1](https://www.w3.org/TR/trace-context-1/), [OpenTelemetry specifications](https://opentelemetry.io/docs/specs/) |
| Technical writing | GE-084, GE-119 | [ASD-STE100](https://www.asd-ste100.org/), Issue 9 (2025); BCP 14; NASA Systems Engineering Handbook, Appendix C |
| Verification | GE-105, GE-117 | NASA Systems Engineering Handbook, Appendices C and D; ECSS-E-ST-10-02C Rev.1, verification methods (informative) |

Additional standards apply when adopted by the project or required by the implemented technology. For public web interfaces, use the applicable accessibility requirements from [WCAG 2.2](https://www.w3.org/TR/WCAG22/) as design and verification guidance; a project-required conformance level remains binding. Do not claim a WCAG conformance level based on isolated checks.

#### Cross-Cutting Protocol Requirements

HTTP implementations MUST follow RFC 9110 regardless of architecture; HTTP caching follows RFC 9111 where applicable. Apply the preferred Problem Details representation in GE-037 only to new structured HTTP error contracts that require one, and preserve supported error contracts. When processing JSON, UUIDs, adopted timestamps, URI references, CloudEvents, OAuth, JWTs, TLS, or trace propagation, apply the corresponding provisions identified in the owning rules at the affected boundary. These requirements do not introduce a transport, identifier, security provider, or observability stack into an application that does not need one.

#### Unavailable or Conflicting Requirements

If a required provision cannot be inspected or verified, identify the resulting uncertainty. Do not invent its content or claim conformance. Resolve material conflicts before implementation; continue independent work where feasible under GE-101. Report unresolved mandatory conformance requirements under GE-117.

### Verification

Use tests, analysis, inspection, or review of design according to the required guarantee (GE-105). Use official validators, conformance suites, and interoperability tests where appropriate and available. A passing schema or type check alone does not establish full protocol conformance.

Conformance claims MUST identify their scope and supporting evidence. Record material deviations or verification limitations in existing project records or the completion report; no separate compliance report is required.

### Related Rules

- GE-101 — Precedence and Execution Mode
- GE-104 — Minimum Sufficient Architecture
- GE-105 — Risk-Based Progressive Verification
- GE-107 — Dependency Selection
- GE-115 — Architecture Decision Records
- GE-117 — Definition of Done
