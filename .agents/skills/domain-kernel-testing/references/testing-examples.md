# SDK test examples

Use these existing suites to choose the smallest test that observes the
contract. Follow the [shared testing rules](../../general-engineering-standards/references/testing.md)
for test design and [Python protocols](../../python-engineering-standards/references/classes-and-oop.md)
when implementing doubles.

## Check rejection and ownership

The [definition shape tests](../../../../tests/unit/modeling/domain/test_definition_shapes.py)
reject duplicate attribute names within a concept. The same name can be valid
in separate collections. Include both cases when changing a naming rule.
The tests also clear caller-owned lists after construction and check the
retained attributes and keys. For an in-place transition, capture the prior
state and assert it survives rejection.

## Observe service behavior

The [definition query test](../../../../tests/unit/modeling/application/test_definition_queries_service.py)
uses a transaction manager and reader that implement their protocols.
It checks exact scope and revision, the order of the read and transaction
completion, and failure on a missing revision. This establishes orchestration.
Use a real database to establish rollback or locking.

## Test recovery against a real backend

Use the [database fixture](../../../../tests/integration/conftest.py) for a
temporary SQLite file and a disposable PostgreSQL schema. The PostgreSQL
case needs the `postgres` extra and a disposable `DK_TEST_POSTGRES_DSN`.
Report a missing backend as skipped.

- In the [idempotency suite](../../../../tests/integration/shared/infrastructure/test_idempotency.py),
  a failure after recording an outcome aborts the transaction. A new
  transaction can claim the same invocation again. For a committed retry,
  verify replay of the original result and absence of duplicate effects.
- For a write interrupted during commit, recover through the original
  operation identity. Check persisted state and audit effects in a fresh
  session before concluding whether the write committed.
- For competing writers, coordinate the ordering with events. See the
  [lease takeover regression](formal-verification.md) for a stale caller
  whose expected version still matches.

## Choose a property that can fail

The [hashing tests](../../../../tests/unit/shared/test_hashing.py) check stable
UTF-8 bytes and key ordering. A useful generated case would permute mapping
insertion order while keeping sequence order fixed. Check expected bytes
independently of the encoder. For exported bundles, the
[portable bundle tests](../../../../tests/integration/modeling/test_portable_bundle.py)
distinguish a transport digest from the hash of the represented content.
