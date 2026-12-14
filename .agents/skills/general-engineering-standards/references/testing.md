# Testing and Automated Enforcement

Apply proportionately to the task and project. Use actual test commands and frameworks. Test infrastructure or architectural patterns only when the code requires them.

## GE-089 — Test Organization

### Requirements

The agent SHOULD separate test hierarchy by test scope and owning feature: `tests/unit`, `tests/integration`, `tests/e2e`, `tests/architecture`, `tests/contract`, `tests/performance`, `tests/fixtures` as needed. Do not create empty categories. Follow established project convention (including co-location). Production build/deployment excludes test files and test-only dependencies.

## GE-090 — Behavior-oriented Test Structure

### Requirements

Test names SHOULD describe behavior in the present tense without a redundant "should" prefix. Separate Arrange, Act, and Assert with blank lines. Use comments only to clarify complex scenarios. Group by component/capability and operation/scenario using idiomatic runner constructs. Follow existing test naming/structure conventions. Test observable public behavior and independently meaningful outcomes, not private methods or incidental call sequences.

Tests MUST be independent; framework callbacks are legitimate. An interaction assertion is acceptable if the interaction itself is a contract (e.g. no persistence on rejected operation).

## GE-091 — Test Doubles

### Requirements

Tests SHOULD use real domain objects, pure policies, mappers, and validators. Use reusable behavioral fakes for suitable dependencies, deterministic clock and ID-generator doubles, and targeted mocks for specific errors or contractual interactions. Do not mock private members or build an elaborate fake to avoid a simple mock.

Test isolation, uniqueness, concurrency, migrations and transactions against real infrastructure. Share behavioral contract tests between fake and production adapters where practical. Fakes cannot establish transactional guarantees.

## GE-092 — Fixtures and Builders

### Requirements

Tests SHOULD use reusable fixture factories with valid deterministic defaults and explicit scenario overrides; fluent builders only for graphs with complex construction requirements. Follow existing fixture location/naming. Use legitimate domain construction; exercise creation factories when testing creation, restoration only when appropriate. Fresh mutable instances per test, no shared mutable test state.

Avoid random fixtures except intentional generative/property testing with reproducible seeds; avoid ID collisions in integration environments. No invariant bypassing or production reliance on test fixtures.

## GE-093 — Semantic Parameterization

### Requirements

Tests SHOULD parameterize equivalent behavior across input variations, boundaries or invalid forms; keep distinct behavior, setup or assertions as separate tests. Avoid conditional assertions that hide multiple behaviors in one table. Every case has a descriptive, individually reported scenario name. Use runner-native support where available.

## GE-094 — Behavioral Coverage

### Requirements

Tests MUST cover applicable guarantees and failure modes. Treat line and branch coverage as diagnostic measures. Respect existing thresholds; no universal coverage percentage applies.

Where present, cover domain invariants, transitions and failure atomicity; value validity, equality and immutability; application outcomes and failure propagation; persistence and concurrency; Unit of Work lifecycle, commit and rollback; mapping round trips; schema boundaries; event processing and deduplication; architecture and regressions.

Tests MUST verify behavior rather than execute lines without meaningful assertions. Do not weaken assertions, change expected behavior or exclude files to satisfy coverage metrics.

## GE-095 — Testing Tooling

### Requirements

The agent SHOULD select language-appropriate test framework and complementary tools in new projects (TypeScript defaults in TS-095). Keep existing project tooling unless migration is authorized. Install only required tools; real infrastructure tests may use containers where appropriate. AI evaluation tools and deployment-specific test arrangements are project-specific.

## GE-096 — Automated Engineering Enforcement

### Requirements

Mechanically verifiable requirements MUST be automated where practical: compilation/type checking, linting/formatting, module boundary and acyclicity analysis, contract tests, real integration tests and CI gates. Use engineering judgment for semantic design, cohesion, naming and abstraction value; avoid bespoke custom lint rules for subjective preferences. Respect existing project tooling.

Do not silently add an unrelated enforcement/migration initiative; use existing checks and propose or implement new ones within authorized scope. Ensure applicable architectural rules cannot be bypassed merely by passing the language compiler. No unsafe suppressions (GE-098).

## GE-098 — Diagnostic Suppression

### Requirements

The agent MUST correct underlying diagnostics before considering suppression. Permit only narrow documented exceptions for unavoidable tooling or third-party limitations, intentional negative type tests or justified generated third-party code exclusions.

Identify the diagnostic and reason, link an upstream issue where available and verify correctness independently. Prohibit unjustified file-wide suppression, blanket type-check disabling, weaker compiler settings or disabled tests used to pass CI. Follow the language-specific suppression syntax.

## GE-105 — Risk-based Progressive Verification

### Requirements

The agent MUST identify project verification commands and requirements. Run targeted checks during implementation, then verify affected components, downstream consumers and relevant guarantees. Run the full pipeline when required or practical.

Match checks to risk: domain tests for invariants, contract tests for schema changes, real storage tests for transactions and migrations, security-negative tests for access changes, architecture checks for restructuring and build checks for production build changes.

Mocked checks do not substitute for required integration evidence. Distinguish verified pre-existing failures from introduced failures; disclose uncertainty. Report commands executed, results, skipped checks and reasons, and limitations. Respect project requirements and authorized scope.


#### Verification Integrity

Verify the required behavior against independently defined acceptance
criteria and applicable contracts.

Tests, assertions, validation, compiler settings,
static analysis rules, or quality gates MUST NOT be weakened to conceal implementation defects.

Modify existing tests when the authorized requirements change
the expected behavior or when evidence establishes that a test
is incorrect.

Preserve coverage of existing behavioral guarantees.

Verify relevant failure conditions, boundary conditions, and
integration behavior in addition to successful execution paths.

#### Verification Failures

Determine whether verification failures result from:

- The implemented changes.
- Existing implementation defects.
- Incorrect verification criteria.
- Environmental or external dependency constraints.

Establish the cause through reproducible evidence where practical.

Correct failures introduced by the implemented changes.

Report unrelated existing failures separately. Do not modify
unrelated functionality solely to obtain a passing verification result.

Existing failures do not establish successful completion of
required verification.

#### Verification Methods

Select verification methods according to the required guarantee: test (execute behavior under defined conditions), analysis (establish properties through technical reasoning), inspection (examine code, configuration, or artifacts), and review of design (evaluate design decisions against requirements). Use required protocol conformance suites or validators where available and applicable. Record sufficient evidence in the existing verification and completion workflow. No formal verification plan or separate record is required for routine changes.


### References

- [NASA Systems Engineering Handbook, Appendices C and D](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) — informative requirements and verification principles.
- [ECSS-E-ST-10-02C Rev.1](https://ecss.nl/standard/ecss-e-st-10-02c-rev-1-verification-1-february-2018/), §4.2.2 — informative verification methods, not an adopted lifecycle.

## Test Review Checklist

- Is each test an observable specification, and would it fail on the regression it claims to prevent?
- Are positive, negative, boundary and rollback/retry cases appropriate to the changed behavior?
- Are fixtures valid, deterministic and independent? Are fakes faithful to the contract without claiming real infrastructure guarantees?
- Do checks run with the project toolchain? Are affected consumers covered?
- Is evidence adequate to support the requested completion status (GE-117)?
