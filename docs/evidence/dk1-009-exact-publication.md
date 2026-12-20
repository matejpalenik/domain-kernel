---
schema_version: 1
id: dk1-009-exact-publication-7f5642c
type: verification
created_at: "2026-12-20T23:47:30Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-009
  base_revision: 7f5642c27a3cf24d29f16ced467d5582d795c381
  workspace_state: dirty
  change_reference: "sha256:9694c3cfa5575c63dea19ab8d2411ba8b18ed01e311da1289a2e0cb1f08de429"
tags: [modeling, publication, authorization, discovery, packaging]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/82"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/81"}
evidence:
  - {kind: contract, ref: docs/architecture/review-and-publication.md}
  - {kind: test, ref: tests/integration/modeling/test_exact_release.py}
  - {kind: test, ref: tests/integration/modeling/test_publication.py}
  - {kind: test, ref: tests/integration/review/test_scoped_review.py}
  - {kind: consumer, ref: development/public_api/consumers/release.py}
  - {kind: consumer, ref: development/wire2/consumer.py.in}
---

# DK1-009 exact publication verification

On `feat/dk1-009-exact-publication`, the change reference covers the implementation
and tests relative to the base. To reproduce it from the committed checkout, run

```sh
base=7f5642c27a3cf24d29f16ced467d5582d795c381
git diff --binary "$base" HEAD -- . ':(exclude)docs/evidence/*' | sha256sum
```

## Observations

- The partial charge fixture retained exactly the estimate and shipping definitions.
  Reopening the exported bytes preserved reviewed support, the original partially
  failed outcome and the treatment reasons. The four unrelated explanations
  remained in private review history and did not occur in the canonical bytes.
- A domestic-only qualification changed the candidate and preparation digests
  while the definition body stayed equal. The stale preparation failed. The public
  comparison showed the new qualification and the first version's bytes stayed fixed.
- The private, named and host-authorized journeys used client-bound actors.
  A withdrawn assertion could not create a release. Withdrawing after success
  preserved identical keyed replay. Changed intent conflicted.
- SQLite and disposable PostgreSQL 18 exercised concurrent distinct labels against
  a common base for the first, subsequent and derived releases. One release won
  each race. A fresh request from the old preparation failed and the winner
  remained recoverable after a later release. The insertion, audit and result
  persistence failures left no committed release from the failed attempt.
- The export checks exercised the default key, including an occupied destination
  and a failed delivery. Recovery reproduced the committed bytes without a second
  publication. Mixed attribution comparisons account for canonical witness order.
- Core wheel and source installation checks exercised the recruitment recipe,
  host-authorized publication, version selection and the independent wire reader
  on Python 3.13. The simulated tour passed pairing, source pins, execution and
  output checks. These are local development runs using uv 0.13.7.

## Limits

Local checks cover selected integration scenarios. The complete CI matrix,
independent review and issue acceptance remain separate checks on the PR head.
The host protects administrative access and supplies identity. Only revocations
recorded in the workspace participate in transaction ordering. Earlier alpha
workspaces and wire 1.0 require their original SDK for reading.
