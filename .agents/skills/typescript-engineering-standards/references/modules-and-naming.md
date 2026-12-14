# TypeScript Modules, Files and Naming

Use project conventions first. These defaults describe the intended target when there is no existing standard or a standards migration is authorized. Do not force this folder layout on simple scripts/packages.

## TS-012 — File Responsibility

### Requirements

Each file SHOULD contain one primary, independently evolving responsibility. Co-locate tightly coupled declarations, constants and schema-derived types; group related errors. Avoid generic catch-all files such as `types.ts`, `utils.ts`, `helpers.ts`, `common.ts` and `misc.ts`. Do not split every export into a separate file (GE-012).

## TS-013 — Kebab-case Role Suffixes

### Requirements

Kebab-case filenames SHOULD use explicit dot-separated role suffixes. Use the role that accurately describes the component, not a mandatory list of files to create.

| Role | Example suffix |
|---|---|
| Entity / aggregate / value object | `.entity.ts` / `.aggregate.ts` / `.value-object.ts` |
| Service / policy / factory | `.service.ts` / `.policy.ts` / `.factory.ts` |
| Repository / port / contract / gateway | `.repository.ts` / `.port.ts` / `.contract.ts` / `.gateway.ts` |
| Mapper / validator / schema | `.mapper.ts` / `.validator.ts` / `.schema.ts` |
| Command / query / DTO | `.command.ts` / `.query.ts` / `.dto.ts` |
| Event / handler / errors | `.event.ts` / `.handler.ts` / `.errors.ts` |
| Controller / module / configuration | `.controller.ts` / `.module.ts` / `.configuration.ts` |
| Fixture / builder | `.fixture.ts` / `.builder.ts` |
| Unit / integration test | `.test.ts` / `.integration.test.ts` (or established test naming) |

Respect required names such as Next.js `page.tsx`, `layout.tsx`, `route.ts` and tool config files. TypeScript imports MUST follow runtime/bundler extension conventions. Names alone do not prove architecture semantics.

## TS-014 — Prescribed Component-type Folders Within Feature Layers

### Requirements

When GE-014 applies, use prescribed component subdirectories rather than flat-by-default layers. Create only needed directories. Example:

```text
src/
  features/banking/
    index.ts
    api/controllers/bank-account.controller.ts
    api/dto/open-bank-account.dto.ts
    api/mappers/bank-account-request.mapper.ts
    application/services/bank-account-command.service.ts
    application/services/bank-account-query.service.ts
    application/commands/open-bank-account.command.ts
    application/ports/bank-account.repository.ts
    application/contracts/banking.contract.ts
    domain/aggregates/bank-account.aggregate.ts
    domain/value-objects/money.value-object.ts
    domain/errors/bank-account.errors.ts
    infrastructure/repositories/postgres-bank-account.repository.ts
    infrastructure/mappers/bank-account-persistence.mapper.ts
    banking.module.ts
  shared/
    domain/value-objects/
    application/ports/
```

No `domain/repositories/` for I/O interfaces (decision 17 supersedes earlier examples). `api` may be absent without HTTP/transport. Do not generate CQRS, repositories, domain directories or Shared Kernel without applicable need.

## TS-015 — Explicit Feature Exports

### Requirements

Expose minimal public feature contracts through explicit named exports from feature-root `index.ts`. Cross-feature imports use that boundary; internal modules import their own concrete modules directly. Construct concrete implementations in feature modules or composition roots. Privileged wiring entry points MUST NOT serve business logic in other features. Prohibit circular feature dependencies and enforce project architecture checks.

```typescript
// features/banking/index.ts
export type {
  Banking,
  WithdrawFundsRequest,
} from "@/features/banking/application/contracts/banking.contract";
```

```typescript
// features/payments/application/services/payment.service.ts
import type { Banking } from "@/features/banking";
```

Noncompliant: a payments service importing a banking domain aggregate or its internal persistence adapter directly. Expose deliberately shared immutable values through controlled contracts only (GE-016).

## TS-019 — Absolute Imports

### Requirements

Internal and cross-feature source imports SHOULD use configured absolute project aliases (`@/features/...`, `@/shared/...` or workspace aliases). Do not use relative imports for ordinary project modules. External packages retain standard imports; Node built-ins use `node:`. Framework-required relative assets and runtime constraints are exceptions.

TypeScript `paths` configures type-checker resolution only. Ensure runtime, bundler and tests resolve aliases and correct ESM extensions. Do not introduce unsupported aliases or assume a Next.js alias works in an unbundled worker.

## TS-020 — Grouping and Type-only Imports

### Requirements

Type-only imports MUST be marked explicitly: `import type` if all type-only, inline `type` when mixed. Consolidate imports from one module where safe. Use blank lines between groups and alphabetical module paths within safe groups:

1. Node built-ins (`node:`).
2. External packages.
3. Shared Kernel/shared modules.
4. Other features via public contracts.
5. Current feature internal modules.
6. Side-effect/assets (preserve required evaluation order; never move them to the end if order matters).

```typescript
import { readFile } from "node:fs/promises";

import { z } from "zod";

import { Money } from "@/shared/domain/value-objects/money.value-object";

import type { Banking } from "@/features/banking";

import type { PaymentRepository } from "@/features/payments/application/ports/payment.repository";
import { Payment, type PaymentStatus } from "@/features/payments/domain/aggregates/payment.aggregate";
```

The example illustrates import grouping. Remove unused and duplicate imports. Enable `verbatimModuleSyntax` where supported by existing module/toolchain settings. Use aliases only for name collisions or interoperability.

## TS-082 — Named Exports

### Requirements

Authored modules MUST use named exports and explicitly named declarations. Prohibit wildcard `export *` in authored code. Export only declarations with legitimate consumers; use explicit aliases where needed. Framework-required defaults, including Next.js pages, layouts and configuration entry points, are permitted. Preserve public names and avoid unrelated renaming.

## TS-085 — Names and Acronym Casing

### Requirements

Names SHOULD use PascalCase for class, interface, type and schema names (`Schema` suffix); lower camelCase for variables, methods, properties and private members; kebab-case for filenames. Prefer uppercase technical acronyms in PascalCase (`HTTPClient`, `APIGateway`, `JSONSchemaValidator`, `UUIDv7Generator`). Preserve established acronym conventions and published SDK names; ordinary camelCase includes `apiUrl`, `repositoryId`, `httpClient`.

Use semantic names, plural collections, `recordsById` and positive boolean names. Avoid arbitrary abbreviations and redundant context. Use the owning component's constant casing; no additional capitalization regime is required.

## TS-086 — Owned Semantic Constants

### Requirements

Class-specific constraints use `static readonly #` fields with semantic names and explicit types. Use named immutable constants in meaningful owning modules when shared. Inline obvious literals. A `const` reference or `as const` does not freeze nested runtime data. Deployment-specific values go to validated configuration, never a generic constants file.

```typescript
export class ContentHashValidator {
  static readonly #sha256HexLength: number = 64;

  private constructor() {}

  public static isValid(value: string): boolean {
    return value.length === this.#sha256HexLength && /^[a-f0-9]+$/.test(value);
  }
}
```

This assumes lowercase hexadecimal SHA-256; a hash of another algorithm/encoding requires its own contract.

## Enforcement

Use project formatter/lint and module dependency analysis where practical. Respect existing build/ESM compatibility; avoid automatic reordering of side-effect imports and behavior-changing initializers. Do not perform repository-wide renames during an unrelated feature change.
