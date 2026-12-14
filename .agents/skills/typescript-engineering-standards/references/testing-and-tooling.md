# TypeScript Testing, Compiler and Tooling

Apply with general testing and agent-workflow references. Project configuration and validation scripts take precedence; no unsolicited tool or module migration. Install only necessary dependencies.

## TS-084 — Intent-oriented JSDoc

### Requirements

JSDoc MUST document public or architectural contracts, expected exceptions (`@throws`), transaction and replay guarantees, non-obvious side effects, lifetime and concurrency assumptions. Use `//` for local rationale. Omit comments that repeat signatures or self-explanatory getters. Remove commented-out code and document only supported guarantees.

Apply GE-119 writing principles to JSDoc and local technical comments. Preserve the selected JSDoc format and documentation of actual guarantees.

## TS-088 — Compiler Strictness

### Requirements

Greenfield projects SHOULD use enhanced compiler strictness. Preserve established settings unless an explicit migration raises strictness; never weaken checks. Recommended correctness options follow. Set module, target, resolution and runtime-specific options for the project:

```json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noImplicitOverride": true,
    "noImplicitReturns": true,
    "noFallthroughCasesInSwitch": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "allowUnreachableCode": false,
    "allowUnusedLabels": false,
    "forceConsistentCasingInFileNames": true,
    "verbatimModuleSyntax": true
  }
}
```

`strict` includes `strictNullChecks`, `strictPropertyInitialization`, `noImplicitAny`, `useUnknownInCatchVariables`, and other strict checks. `verbatimModuleSyntax` is conditional on module/runtime compatibility; do not insert it into a CommonJS build that cannot support it. Use matching build/test configs. Verify arrays/maps with `noUncheckedIndexedAccess`, omit optional fields under `exactOptionalPropertyTypes`, preserve project runtime module alias support.

This supersedes the earlier immediate choice B: do not automatically change established project settings.

## TS-089 — Test Directory Default

### Requirements

Tests SHOULD be organized by category and feature, including `tests/unit/features/banking/...`, `tests/integration/...`, `tests/e2e/...`, `tests/architecture/...`, `tests/contract/...` and `tests/fixtures/...` as needed. Preserve existing layout and suffixes; defaults are `.test.ts` and `.integration.test.ts`. Do not create empty directories. Exclude test files and dependencies from production output.

## TS-090 — Behavior and Structure

### Requirements

Test descriptions SHOULD use concise present-tense behavior (`it("rejects ...")`). Group tests by capability or operation with `describe`. Separate Arrange, Act, and Assert with blank lines. Use comments for complex scenarios. Follow existing test convention. Test real public behavior, not private implementation. Framework test callbacks are allowed. Example (assumes valid fixture/occurrence contracts):

```typescript
import { describe, expect, it } from "vitest";

describe("BankAccount", () => {
  describe("withdraw", () => {
    it("preserves the balance when funds are insufficient", () => {
      const account = BankAccountFixture.withBalance(100);

      expect(() => account.withdraw(Money.of(200, Currency.CZK)))
        .toThrow(InsufficientFundsError);

      expect(account.balance.minorUnits).toBe(100);
    });
  });
});
```

Use the real domain's method signature, event occurrence and types; this snippet illustrates test structure rather than a prescribed banking API. Check relevant state/event failure atomicity instead of only `toBeDefined()`.

## TS-091 — Real Objects, Fakes and Targeted Mocks

### Requirements

Prefer real domain classes, deterministic fixtures and typed behavioral fakes. In-memory repository fakes are permitted but cannot establish isolation or optimistic locking. Use targeted `vi.fn` or equivalents for specific failures or contractual interactions, with `satisfies` or typed mocks. Do not access or mock private members or bypass `#` privacy through casts.

Verify storage and transactions through integration tests.

```typescript
export class FixedClock implements Clock {
  readonly #timestamp: Timestamp;

  public constructor(timestamp: Timestamp) {
    this.#timestamp = timestamp;
  }

  public now(): Timestamp {
    return this.#timestamp;
  }
}
```

Use real immutable `Timestamp` from the domain. Deterministic ID fakes use valid branded values; never cast arbitrary strings as domain identifiers.

## TS-092 — Fixture Factories

### Requirements

Tests SHOULD use static fixture classes (`.fixture.ts`) with valid deterministic defaults and explicit overrides. Use fluent builders (`.builder.ts`) for complex graphs only. Create fresh mutable aggregates per test and preserve invariants. Test creation through creation factories; use `reconstitute` only for relevant restoration fixtures. Prevent integration storage collisions and seed deliberate generative tests.

```typescript
export class BankAccountFixture {
  private constructor() {}

  public static reconstitute(
    overrides: Partial<BankAccountSnapshot> = {},
  ): BankAccount {
    return BankAccount.reconstitute(Object.freeze({
      id: BankAccountIdSchema.parse(
        "019b1234-0000-7000-8000-000000000001",
      ),
      balanceInMinorUnits: 0,
      ...overrides,
    }));
  }
}
```

This matches the simplified scalar snapshot in TS-078; add actual required fields and use valid domain values. Nested values MUST already satisfy immutability.

## TS-093 — Parameterized Tests

### Requirements

Tests SHOULD use `it.each` or an equivalent construct for the same behavior across different values. Separate cases that require different behavior, arrangements, or assertions. Use descriptive, independently reported case names. Avoid conditional assertions.

```typescript
it.each([
  { scenario: "negative values", value: -1 },
  { scenario: "values above the upper bound", value: 101 },
  { scenario: "NaN", value: NaN },
])("rejects $scenario", ({ value }) => {
  expect(() => Percentage.of(value)).toThrow(InvalidPercentageError);
});
```

Use project error class and domain constraints. Do not impose numeric coverage solely because tests are parameterized.

## TS-095 — Greenfield Test Tooling

### Requirements

Greenfield defaults: Vitest for unit and integration tests; Testing Library with Vitest for React; Testcontainers for required infrastructure; Playwright for browser E2E; fast-check for justified property tests; static and architecture tests for boundaries. Install only applicable dependencies. AI evaluation tools, integration arrangements and CI are project-specific.

Preserve established Jest, Node.js test runner and other frameworks unless migration is authorized. Type-check tests where appropriate; transpilation alone is not type checking.

## TS-096 — Automated Enforcement

### Requirements

Engineering enforcement MUST use the compiler, project formatter, type-aware ESLint, dependency analysis (for example, dependency-cruiser), and architecture, contract, and integration tests where practical. Adopt the project's existing tools/rules rather than adding all tools. Candidate mechanisms, not universal configurations:

| Requirement | Candidate enforcement |
|---|---|
| Strict types / no unsafe `any` | TypeScript; `@typescript-eslint/no-explicit-any`, type-aware unsafe-use rules |
| Explicit access modifiers / native # fields | `@typescript-eslint/explicit-member-accessibility` configured to allow native private syntax; project/static rule for forbidden TypeScript-private members |
| Type-only imports / grouping | `@typescript-eslint/consistent-type-imports`, project import ordering tooling |
| Exhaustive closed unions | `@typescript-eslint/switch-exhaustiveness-check` and `never`/total mappings |
| Unsafe assertions / non-null | Relevant type-aware lint rules, explicit documented exceptions |
| Named exports / no wildcard / Promise chaining | Existing lint rules or focused syntax checks with framework/interop exceptions |
| Inward dependencies / cross-feature boundaries / cycles | dependency-cruiser or project architecture tests |
| Deep runtime immutability / invariants | Behavioral tests, not only lint |
| Unit of Work / concurrency / migrations | Real integration tests when these mechanisms exist |
| Published schemas | Contract baselines and compatibility/immutability checks |
| Cohesion / semantic DRY / applicability | Skill and review |

Do not enable incompatible rules blindly (e.g. a blanket type-alias-vs-interface rule conflicts with TS-021). Preserve side-effect import/field initialization order. Confirm rule names and supported options for installed versions. Custom rules only where worthwhile; no stylistic migration outside scope. Apply CI checks according to project requirements.

## TS-097 — Formatting Defaults

### Requirements

Default to Prettier in greenfield projects; retain existing formatter configuration, including Biome. Use semicolons, double quotes for TS strings and JSX attributes, two-space indentation, trailing commas where supported, preferred width 80 rather than a hard limit, LF, final newline, bracket spacing and parenthesized arrow arguments. Do not align manually.

```json
{
  "semi": true,
  "singleQuote": false,
  "jsxSingleQuote": false,
  "trailingComma": "all",
  "tabWidth": 2,
  "useTabs": false,
  "printWidth": 80,
  "bracketSpacing": true,
  "arrowParens": "always",
  "endOfLine": "lf"
}
```

Use the actual formatter, not a manually applied approximate style. Do not reformat unrelated files to force this default.

## TS-098 — Diagnostic Suppression

### Requirements

Prohibit `@ts-ignore`, `@ts-nocheck` and unjustified file-wide ESLint disables in authored code. Allow narrowly scoped `@ts-expect-error` only for verified unavoidable third-party or tooling limitations and negative type tests. Document the specific reason and upstream issue where available. Use targeted `eslint-disable-next-line <rule>` with justification where necessary.

Resolve underlying diagnostics first. Do not weaken tsconfig or remove tests to pass CI. An unused `@ts-expect-error` produces a diagnostic, but the directive does not identify the suppressed error. Generated third-party exclusions require justification; suppression rationale MUST be supported by evidence.

## TS-099 — ESM Default

### Requirements

New projects SHOULD use native ECMAScript modules. Retain established CommonJS unless migration is authorized. Use `import` and `export`, not `require` or `module.exports` in authored ESM code. Import Node built-ins through `node:`.

Configure module, target and resolution for the Node, bundler, framework and test runtime, including native ESM extensions and aliases. Use `verbatimModuleSyntax` when compatible. Dual ESM/CJS distributions require a consumer compatibility need. Select tsconfig for the deployment target rather than applying one universal configuration.

Verify module resolution and emitted syntax against the supported compiler, ECMAScript module semantics, and runtime documentation; a TypeScript alias alone does not establish runtime resolution.

### References

- [ECMAScript specification](https://tc39.es/ecma262/) — module semantics.
- [TypeScript modules documentation](https://www.typescriptlang.org/docs/handbook/modules/introduction.html) — supported compiler/module resolution.

## Verification and Completion

Use real project scripts from package/workspace configuration. Run targeted checks during development and broaden to affected consumers and risk as required by GE-105; full validation where practical/required. Use only available project commands, silently exclude failures, or claim a build/tests passed if not executed. Respect project-specific thresholds (GE-094).

Review final diff and report actual evidence under GE-117. None of these defaults mandates migrating existing build/test infrastructure in a normal change.
