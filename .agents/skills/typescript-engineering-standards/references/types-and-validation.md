# Type Safety, Schemas and Immutable Values

Apply with GE-021, GE-023–030, GE-034, GE-058, GE-070, GE-075/076. Zod and Immer are accepted TypeScript tooling when relevant; use project-supported versions. The examples use Zod 4 APIs; do not automatically upgrade an established project to obtain a particular syntax.

## TS-021 — Interface versus Type Alias

### Requirements

Behavioral contracts MUST use `interface`. Data structures, commands, queries, DTOs, configuration, records, unions, and type composition MUST use `type`. Rich domain objects MUST use classes, except for branded primitives. Prohibit intentional declaration merging except justified third-party module augmentation. Neither interfaces nor aliases validate runtime data. Derive serializable types from schemas (TS-075).

```typescript
export interface Clock {
  now(): Timestamp;
}

export type EventOccurrence = {
  readonly eventId: DomainEventId;
  readonly occurredAt: Timestamp;
};
```

The second type is an internal contract containing immutable domain values, not a serializable transport DTO.

## TS-022 — No TypeScript Enums

### Requirements

New target-standard code MUST NOT use TypeScript `enum` or `const enum`. Use native constant objects with literal union types when named runtime values are required; otherwise use plain unions. Freeze immutable runtime constants; `as const` is compile-time only. Zod `z.enum()` is permitted for schema validation.

```typescript
export const PaymentStatus = Object.freeze({
  Pending: "pending",
  Completed: "completed",
  Failed: "failed",
} as const);

export type PaymentStatus =
  (typeof PaymentStatus)[keyof typeof PaymentStatus];

export type SortDirection = "ascending" | "descending";
```

## TS-023 — Explicit Contracts, Inferred Locals

### Requirements

Class fields, constructor and method parameters, public and private method return values, getter and factory return values, and exported data contracts MUST have explicit type annotations. Annotate async returns as `Promise<T>`. Infer clear local and contextual callback types; annotate ambiguous empty collections and uninitialized declarations. Exported constant objects may infer through `as const` or `satisfies`.

Explicit signatures prevent contract drift with implementation return types.

```typescript
public async getById(id: BankAccountId): Promise<BankAccount> {
  const account = await this.#repository.getById(id);
  return account;
}
```

## TS-024 — Assertions and Narrowing

### Requirements

The implementation MUST NOT silence errors with `as T`, postfix non-null `!`, definite-assignment assertions, `as unknown as T` or `as any`. Prefer `satisfies`, `as const`, discriminants, runtime parsing and tested type guards or assertion functions.

Allow narrow documented exceptions for unavoidable interoperability or typing limitations with independent evidence (TS-098). Validate untrusted data before constructing domain values. `satisfies` verifies a static type without overriding inference, not runtime validity. A predicate MUST verify the condition TypeScript trusts.

```typescript
const input: unknown = JSON.parse(content);
const command = RegisterRepositoryCommandSchema.parse(input);
```

Noncompliant: `const command = JSON.parse(content) as RegisterRepositoryCommand`.

## TS-025 — Discriminated Unions

### Requirements

Discriminated unions MUST represent states or variants with different required data. Independent optional metadata remains optional. Use a rich aggregate for transition rules; a union does not authorize transitions or guarantee runtime validity.

```typescript
export type PaymentState =
  | { readonly status: "pending" }
  | { readonly status: "processing"; readonly startedAt: Timestamp }
  | {
      readonly status: "completed";
      readonly transactionId: TransactionId;
      readonly completedAt: Timestamp;
    }
  | { readonly status: "failed"; readonly reason: string };
```

If serializable, define an equivalent strict Zod discriminated union and derive output types. Avoid a single status plus multiple conditionally required optional fields.

## TS-026 — Absence Semantics

### Requirements

Internal absence SHOULD use `undefined`, and optional properties SHOULD be omitted when absent, particularly with `exactOptionalPropertyTypes`. Reserve `null` for a distinct meaning or an external schema or database contract; map nullable storage values at the boundary. Use `T | null | undefined` only for three distinct meanings.

Return empty readonly arrays or pages for no results and `void` for no return value. Check null and undefined explicitly when zero, empty or false are valid. Patch contracts may distinguish omission (unchanged), null (clear) and value (set). Apply GE-044 lookup semantics.

## TS-027 — Deep Runtime Immutability

### Requirements

Public data contracts MUST enforce recursive readonly types and deep runtime immutability. `Readonly<T>`, `as const` and shallow `Object.freeze` are insufficient. Protect nested records, arrays and their elements. Avoid mutable `Date`, `Map`, `Set`, typed arrays, mutable class instances and opaque unvalidated objects in serializable data contracts.

Represent times with validated ISO strings or safe scalars and convert at boundaries.

Use immutable values in domain snapshots and return frozen copies or safe immutable collections, not mutable backing arrays or child references. A frozen `Date` still supports `setTime`; class methods can mutate private fields on frozen objects. Use readonly `#` fields and invariant-preserving behavior for rich values.

Live services, repositories, `AbortSignal`s and aggregates have reference and lifetime contracts rather than immutable DTO contracts (GE-027).

## TS-028 — Zod, Immer, and Native Domain Classes

### Requirements

Use Zod for schema-derived immutable plain-data contracts and Immer for required plain-data updates. Native classes enforce rich value-object immutability. Immutable.js persistent collections are optional for justified specialized workloads, such as benchmarked large graph updates, not standard DTOs. Introduce dependencies only for applicable requirements.

- Zod `.readonly()` freezes the parsed node, **not all descendants**. Apply it to every object/array/tuple node, including nested variants. Reject opaque mutable objects, cycles, and unsupported representations for serializable contracts. A schema using `z.unknown()`/opaque references alone is not a deep-immutability guarantee.
- Immer `produce`/`freeze(value, true)` operate on supported plain-data trees. Ensure auto-freezing remains enabled in production where used. `freeze` freezes the supplied object; `produce` can freeze values shared into its result. Do not freeze caller-owned mutable data unexpectedly; construct/parse independent owned plain data or accept a verified immutable base, then apply updates. Do not rely on deep-freezing pre-frozen shallow roots or arbitrary class/collection internals. Keep drafts within their producer, never expose them. Re-validate changed data against contract constraints as needed.
- Build immutable data once at appropriate boundaries; do not repeatedly clone large immutable records. Test root and nested mutation/alias protection, including production configuration. The runtime guarantee is the requirement, not simply importing the library.

Example schema and update (owned plain data; immutable base):

```typescript
import { produce } from "immer";
import { z } from "zod";

export const InspectionOptionsSchema = z.strictObject({
  paths: z.array(z.string().min(1)).readonly(),
  metadata: z.strictObject({
    source: z.string().min(1),
  }).readonly(),
}).readonly();

export type InspectionOptions = z.infer<typeof InspectionOptionsSchema>;

export class InspectionOptionsEditor {
  private constructor() {}

  public static withPath(
    options: InspectionOptions,
    path: string,
  ): InspectionOptions {
    const validatedPath = z.string().min(1).parse(path);
    const next = produce(options, (draft) => {
      draft.paths.push(validatedPath);
    });

    return next;
  }
}
```

Assumes `options` was created through its schema and Immer autoFreeze is enabled; if updates affect cross-field/schema constraints, parse the result or otherwise enforce those constraints. Do not apply generic freeze to `Money`, live domain objects, maps or service contexts.

## TS-029 — Domain Value Objects

### Requirements

Use native immutable classes and semantic factory methods for meaningful composite domain concepts and behavior (e.g. `Money`, `SourceRange`, `Timestamp`), not every unconstrained string. See TS-006/032. Never use a mutable Date reference as the private state of a purported immutable value; store a validated scalar and return a canonical string or independent copy.

Branded identifiers are deliberately lightweight (TS-030).

## TS-030 — Validated Branded Identifiers

### Requirements

Domain identifiers MUST use Zod-branded primitives. Validate them at construction and boundaries; brands are compile-time only and casts MUST NOT forge them. Use native equality and Map/Set key semantics rather than class reference equality. Domain factories accept validated types. Preserve distinct brands for distinct concepts with identical representations.

```typescript
import { z } from "zod";

export const RepositoryIdSchema = z.uuidv7().brand<"RepositoryId">();
export type RepositoryId = z.infer<typeof RepositoryIdSchema>;

export const RevisionIdSchema = z.uuidv7().brand<"RevisionId">();
export type RevisionId = z.infer<typeof RevisionIdSchema>;
```

`RepositoryIdSchema.parse(raw)` is the construction boundary; an additional factory class that merely delegates to this schema is not mandatory. A content hash may instead use a validated format schema and brand. If an existing contract accepts other UUID versions, keep that validation contract until an authorized migration; only newly generated identifiers use the chosen generation default.

For UUID-based identities, validate the contractually permitted UUID version and variant as required by GE-058. A generic brand or parser does not establish generator conformance or authorization.

## TS-058 — UUIDv7 Generation

**Applicability:** New identifiers for which GE-058 selects UUIDv7.

### Requirements

Use the application's `IdGenerator<TId>` port and infrastructure implementation backed by an approved UUIDv7 generator (runtime or project-selected library). Validate produced IDs with the corresponding schema; no global generator calls in domain code. UUIDv7 is not a strict ordering key or secret token.

`z.uuidv7()` validates UUIDv7 in Zod 4; use equivalent supported validation for other installed versions. Dependency selection remains project-specific (GE-107).

Use a runtime or maintained library implementation that conforms to RFC 9562. Do not require UUIDv7 validation of existing externally assigned identifiers with a different supported contract. Follow GE-058 for version selection and ordering/security limitations.

### References

- [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562), §§4, 5.7, 6.2, 8 — normative for adopted UUIDs.

## TS-070 — Exhaustiveness

### Requirements

Closed variants MUST be handled exhaustively. Use `never` at unreachable default and type-aware switch checking, or a total lookup table checked by `satisfies Record<Union, Value>`. No permissive default for an unhandled domain variant.

```typescript
export class PaymentCancellationPolicy {
  static readonly #rules: Readonly<Record<PaymentStatus, boolean>> =
    Object.freeze({
      pending: true,
      completed: false,
      failed: false,
    } satisfies Record<PaymentStatus, boolean>);

  private constructor() {}

  public static canCancel(status: PaymentStatus): boolean {
    return this.#rules[status];
  }
}
```

For complex branches, `const unexpected: never = variant; throw new UnexpectedVariantError(unexpected);` at the unreachable branch enforces exhaustiveness; use the project's typed error. Untrusted open values MUST be parsed before lookup. Adding a status MUST cause missing mapping/case errors. Use `@typescript-eslint/switch-exhaustiveness-check` configured to avoid masking missing variants with default clauses.

## TS-075 — Schema-first Data Contracts

### Requirements

Serializable boundary contracts MUST co-locate Zod schemas with their derived `z.infer` or `z.output` types. Use `z.input` when input and output differ. Do not maintain duplicate manual types or interfaces. Prefer strict object schemas throughout nested strict boundaries, including output and persistence mapping, and apply readonly recursively.

Internal algorithms, behavioral interfaces, trusted factory parameters and dependency contexts do not need Zod. Keep domain aggregates as rich objects with domain-owned invariants.

```typescript
export const RegisterRepositoryCommandSchema = z.strictObject({
  repositoryId: RepositoryIdSchema,
  name: z.string().min(1),
  url: z.url(),
  configuration: z.strictObject({
    incremental: z.boolean(),
    excludedPaths: z.array(z.string()).readonly(),
  }).readonly(),
}).readonly();

export type RegisterRepositoryCommand = z.infer<
  typeof RegisterRepositoryCommandSchema
>;
```

Illustrative data contract only; applicable URL/protocol restrictions and business constraints MUST match requirements, not be inferred from `z.url()` alone.

Apply GE-075 to shared or externally governed schemas. Generate compatible JSON Schema or OpenAPI descriptions from Zod where practical and required by consumers; verify dialect compatibility, refinements, transformations, and serialization behavior rather than treating generated descriptions as complete runtime validation.

### References

- [JSON Schema](https://json-schema.org/specification) and [OpenAPI](https://spec.openapis.org/) — adopted external contract revisions; do not replace Zod for owned contracts.

## TS-076 — No Implicit Zod Coercion

### Requirements

The implementation MUST NOT use `z.coerce.*` in target-standard code. Define correct raw types and explicit `.transform()`, `.pipe()` or justified `.preprocess()` conversions. Normalize only under the contract. Reject invalid input instead of accepting it through `.catch()` or silent fallback. Explicit contract defaults are permitted. Strict boundaries and published versions reject unknown keys.

Validate HTTP and environment string lexical forms before conversion; `Boolean("false")` and `Number("")` do not validate input.

```typescript
export const ListQuerySchema = z.strictObject({
  limit: z.string()
    .regex(/^[1-9]\d*$/)
    .transform(Number)
    .pipe(z.number().int().min(1).max(100)),
  includeFailed: z.enum(["true", "false"])
    .transform((value) => value === "true"),
}).readonly();

export type ListQueryInput = z.input<typeof ListQuerySchema>;
export type ListQuery = z.output<typeof ListQuerySchema>;
```

Limits are example contract values, not universal requirements. `.transform(Number)` is intentional after checking the lexical domain and is followed by numeric validation.

For JSON and external protocol boundaries, apply GE-076, including its scoped tolerance for extensions required by external specifications. Do not weaken strict owned schemas. Do not assume `z.url()` or `z.iso.datetime()` implements every RFC 3986 or RFC 3339 profile; validate the exact required lexical and semantic constraints.

## TS-100 — No Unchecked Any

### Requirements

Target-standard code MUST NOT introduce explicit or implicit `any` by default. Use `unknown` for untrusted input, caught exceptions, JSON or SDK returns and dynamic values; narrow or validate before use. Preserve relationships with generics. `Record<string, unknown>` describes dynamic keys but does not validate values.

Permit narrow documented exceptions for necessary advanced generic constraints or third-party limitations; justified generated declaration exclusions are permitted. Do not use `any` to bypass diagnostics. `unknown` may not substitute for `any` in contravariant constraints; resolve the type relationship without unsafe assertions.

## Implementation references

- Zod API: https://zod.dev/api (readonly, strict objects, branding, UUIDs, transforms).
- Immer API: https://immerjs.github.io/immer/api/ and freezing: https://immerjs.github.io/immer/freezing/.
- Verify exact installed-version APIs and runtime guarantees before implementing. Test nested immutability and validation rather than assuming a library import suffices.
