# TypeScript — fast-check

**Applicability:** Property-based tests in JavaScript or TypeScript using fast-check.

Follow PBV-001 through PBV-010. When TypeScript engineering standards are available,
apply TS-007, TS-024/030/075/076, TS-089/090/091/092/093/095/098 as applicable.
Test callbacks are permitted. Use classes for ordinary supporting behavior, not
wrapper classes around required runner callbacks.

## Setup

Inspect the owning `package.json`, workspace settings, lockfile, test runner,
`tsconfig`, and existing scripts. If no compatible property library exists and
the task warrants one, add fast-check as a development dependency. For example,
from the owning package, use **one** applicable command:

```bash
pnpm add -D fast-check
npm install --save-dev fast-check
yarn add --dev fast-check
```

Use the repository's package manager and workspace targeting syntax. Preserve
its lockfile and compatible versions. For a new project with the TypeScript
engineering skill, Vitest is the default when appropriate; do not replace Jest,
Node's test runner, or another established runner.

Use `fc.assert(fc.property(...))` inside an ordinary test. For asynchronous
operations, use `fc.asyncProperty` and await the assertion. Run the existing
runner command against the targeted file and applicable test/type checks.
If using a Vitest project, `pnpm exec vitest run <test-file>` is an illustrative
command, not a required new script. Inspect the project's configuration first.

## Examples

The [example README](../assets/examples/README.md) defines a small capacity-pool
contract. Read the [TypeScript property tests](../assets/examples/typescript/capacity-pool.test.ts)
for accepted operations, rejected operations, and a stateful command sequence.
The [example implementation](../assets/examples/typescript/capacity-pool.ts) is
only a teaching fixture. In a real repository, import the actual product object
or service through its supported boundary.

- Use `fc.integer`, `fc.record`, `fc.oneof`, `fc.array`, and dependent arbitraries
  as appropriate to the domain. Preserve input values during execution.
- For command histories, use `fc.commands` with `fc.modelRun` or `fc.asyncModelRun`.
  Use `fc.scheduledModelRun` or the supported scheduler only when asynchronous
  execution is relevant. The scheduler does not automatically control external I/O.
- The example uses explicit command classes; do not mirror the production class
  hierarchy in the oracle.
- Keep run counts and bounds local to the property when they differ from project
  defaults. `numRuns` is a requested exploration count, not a proof of coverage.
- If a supported fast-check 4.x run uses `interruptAfterTimeLimit`, enable
  `markInterruptAsFailure` or inspect the run details so a shortened run cannot
  silently pass. Consult version-specific timeout semantics. A runner timeout
  does not necessarily cancel underlying asynchronous I/O.

## Reproduction

Capture the failing test name, minimal counterexample, seed, path, fast-check
version, code revision, and relevant configuration. Temporarily replay using the
reported `seed` and `path` in `fc.assert` options. For `fc.commands`, also supply
the reported `replayPath` to `fc.commands`. Remove temporary replay-only options
once the defect is understood and preserve a stable regression case if useful.
Do not treat a replay of one case as a full generated run.

## References

- [fast-check documentation, stable 4.x](https://v4.fast-check.dev/) — consult the documentation for the installed major version.
- [fast-check configuration](https://fast-check.dev/docs/configuration/), [model-based testing](https://fast-check.dev/docs/advanced/model-based-testing/), and [timeouts](https://fast-check.dev/docs/configuration/timeouts/) — consult version-matched docs; the main site may document a preview major.
