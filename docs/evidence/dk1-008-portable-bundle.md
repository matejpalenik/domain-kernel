---
schema_version: 1
id: dk1-008-portable-bundle-74786b2
type: verification
created_at: "2026-12-20T18:25:51Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-008
  base_revision: 74786b27f8ce603d99e066caf2ab9ec76a6b8c8d
  workspace_state: dirty
  change_reference: "sha256:6171e33504ec881ba640d9c39a68574145fb237e148ce61813d34fd8f759951e"
tags: [modeling, bundles, attribution, discovery, packaging]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/81"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/82"}
evidence:
  - {kind: contract, ref: docs/architecture/bundles-and-interoperability.md}
  - {kind: test, ref: tests/unit/modeling/domain/test_wire2_codec.py}
  - {kind: test, ref: tests/integration/modeling/test_wire2.py}
  - {kind: fixture, ref: tests/integration/modeling/fixtures/wire2/hashes.json}
  - {kind: fixture, ref: tests/integration/modeling/fixtures/wire2/refusals.json}
  - {kind: consumer, ref: development/wire2/consumer.py.in}
---

# DK1-008 portable bundle verification

The [controlled reader](../architecture/bundles-and-interoperability.md#controlled-wire-20-reader)
was exercised on `feat/dk1-008-portable-bundle` with uv 0.13.7. The change
reference covers tracked and new implementation inputs. It excludes this
record and the pre-existing pull request template.

```sh
base=74786b27f8ce603d99e066caf2ab9ec76a6b8c8d
{ git diff --name-only "$base"; git ls-files --others --exclude-standard; } |
  grep -vxF -e .github/pull_request_template.md -e docs/evidence/dk1-008-portable-bundle.md |
  LC_ALL=C sort -u | xargs sha256sum | sha256sum
```

## Oracle and results

The [reference calculation](../../tests/integration/modeling/fixtures/wire2/reference.py)
specifies the bodies, assertions, authorities, attempt records and expected
digest inputs directly. Running a copy with isolated Python and comparing
the three archives and [hash inventory](../../tests/integration/modeling/fixtures/wire2/hashes.json)
reproduced all four files byte for byte. It imports only the standard library.
The tests consume frozen bytes. Independent engineering review and separate
acceptance of the contract and vectors remain open.

| Acceptance | Check and observation |
|---|---|
| AC-01, AC-02 | The replacement refused both historical archives and future versions before reading domain records. All three 2.0 archives matched their expected review, candidate, preparation, release and transport digests and serialized identically. An independent Draft 2020-12 validator accepted the schema and fixtures. |
| AC-03, AC-04 | The catalogue has an authored product and no run. The estimate retains its schedule citation, tax condition, scoped exception and justified comparison exclusion. Orders preserve confirmed and inferred origins, a retired revision, its replacement and a pinned catalogue. Changed selectors, witnesses, proof, qualifications and approval references failed. |
| AC-05 | The [mixed review](dk1-007-scoped-review.md#mixed-workspace-for-81-82-and-99) retains the estimate alone. Comparison requires both endpoints. Missing endpoints, altered pins, disconnected private records, stale mappings and inconsistent shared citations failed. One approval or mapping can cover two occurrences. Correction requires changed witnesses on an approval. |
| AC-06 | The reader distinguished a one-byte change, candidate and release hashes from the trusted transport digest. Restoring the original succeeded. All 36 [refusal recipes](../../tests/integration/modeling/fixtures/wire2/refusals.json) reproduced their modified payload hashes and exact issue codes and fields after resealing. |
| AC-07 | The reader accepted 67,108,864 bytes and refused one more. Depth 96 reached shape validation and 97 failed the depth check. Dependency depth 16 passed and 17 failed. Duplicate keys, invalid numerics and unknown tags failed. Generated cases covered set order and unexpected fields. |
| AC-08, AC-09 | Fresh core installations on CPython 3.13.5 and 3.14.10 validated and browsed the releases through the package root. Both rejected six invalid typed calls. The consumer checked directional pages, self-links, stale and foreign concepts, retired reads and unchanged bytes. An audit hook refused file opens, sockets, SQLite connections and subprocesses during consumption. |
| AC-10 | The 46-test baseline passed. The wider 74-test regression selection passed with SQLite and disposable PostgreSQL 18.6. Both ordinary distributions passed core consumer and typing checks on both Python versions, including 527 exports and 22 rejected calls per installation. The full SDK coverage gate remains open. |

## Reproduction

Run from the root with the locked SDK test environment. For the regression
selection, provide `DK_TEST_POSTGRES_DSN` for a disposable database. Detached
checks require no database or provider.

```sh
uv run --locked --no-sync pytest -q --tb=short \
  tests/unit/modeling/domain/test_wire2_codec.py \
  tests/integration/modeling/test_wire2.py \
  --cov=domain_kernel.modeling.domain.portable \
  --cov=domain_kernel.modeling.application.portable --cov-report=term-missing
uv run --locked --no-sync pytest -q --tb=short \
  tests/unit/modeling/domain/test_bundle_scalars.py \
  tests/integration/modeling/test_historical_bundle.py \
  tests/integration/modeling/test_portable_bundle.py \
  tests/integration/modeling/test_publication.py \
  tests/integration/modeling/test_published_dependencies.py \
  tests/unit/shared/domain/test_definition_support.py \
  tests/unit/shared/domain/test_attribution_selectors.py \
  tests/unit/review/domain/test_review_closure.py \
  tests/integration/review/test_scoped_review.py
uv run --locked --no-sync python -m development.wire2.check
uv build --no-sources
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks --core-only \
    --wheel dist/*.whl --source dist/*.tar.gz --python "$version"
done
```

The [staging check](../../development/wire2/check.py) copies the sources,
removes both portable package exclusions, changes the local build version to
`0.1.0+wire2.check` and replaces only the copied `bundles.py` with the reader
exports. It installs the wheel without extras, copies the examples, checks
types and launches the consumer in isolated mode. The normal wheel and
source archive exclude the replacement and matched a second build exactly.

| Artifact | SHA-256 |
|---|---|
| Disposable reader wheel | `233af35f2a50a36da4baf3fd1649a1ccdff673eecd5d649947ae37d37df0a161` |
| Ordinary wheel | `63d516d55e8e764a4d912a8b48e1b60cdbf3ba70c0dcb3f273983cedecba0054` |
| Ordinary source archive | `70bd892fdfa7fd374779d94996986f2f4e0ca77c9d69d3920589d37a54229168` |

## Verification limits and handoff

The 94 focused tests passed with 92% branch-aware coverage of the two new
packages. The complete pre-commit run passed, including fast unit tests.
After the final source occurrence and correction changes the focused suite,
installed reader matrix and repository static checks were repeated. The
local installation matrix covered core consumers. CI retains the individual
and combined optional profiles.

On an earlier working tree, `pnpm check:sdk --env-mode=loose` passed static
checks. The coverage run was interrupted to diagnose two SQLite failures
after 117 passes and one skip for unavailable Docling layout and OCR assets.
[Lease takeover](../../tests/integration/discovery/test_discovery_lease_takeover.py)
timed out waiting five seconds for its gateway while unit tests ran concurrently.
The test passed with coverage on its own on both the base revision and the
feature branch, with the original timeout. The SQLite
[cancellation check](../../tests/integration/discovery/test_discovery_recovery.py)
observed `EXTRACTING` instead of `CANCELLED` during the interrupted run.
It passed separately under coverage. The exact cause remains unconfirmed.
PostgreSQL started and served the regression tests. No timeouts or discovery
code were changed.

The [cutover](../architecture/bundles-and-interoperability.md#detached-reads-and-activation)
belongs to DK1-009. Repeat installed consumption against real publications
when both public entry points switch. Digest checks establish consistency
and, with a trusted external reference, artifact identity. They cannot
establish source truth, reviewer authority or semantic entailment.
