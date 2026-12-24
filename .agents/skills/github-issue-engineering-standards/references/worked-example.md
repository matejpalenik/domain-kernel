# Open a published model after a definition is restored

## Business context and expected behavior

A logistics company shares the definitions used in its warehouses in a
file called a bundle. When a new depot opens, its inventory team loads
the bundle into the depot's application so staff can look up the same
terms as the other warehouses.

The company approved the definition of “product” in revision 1, took it
out of use in revision 2 and approved it again in revision 3. Today the
depot's application sees approvals at 1 and 3, treats the gap as a missing
approval and rejects the whole file. Staff cannot look up any definitions.

After the fix, the application checks the record of taking “product” out
of use, called a retirement. If that record explains the gap, the file opens
and a depot worker looking up “product” sees revision 3. If the record is
missing or refers to different content, the application still rejects the file.

## Scope and sources

The depot scenario illustrates a historical defect from [issue #81](https://github.com/matejpalenik/domain-kernel/issues/81).
The IDs below are local to the example. The defect was reported during
[review of PR #134](https://github.com/matejpalenik/domain-kernel/pull/134#discussion_r4994721754).
The example describes the behavior covered by the tests at `234380a`.

- **Change** Validate the history of a restored definition when reading a wire 2.0 bundle.
- **Preserve** Ordinary revisions remain readable and reopening a valid file preserves its bytes on serialization.
- **Exclude** Changes to the file format, publication and the producer's workspace.
- **Sources** [Retirement and restoration](https://github.com/matejpalenik/domain-kernel/blob/234380abd0d93d7b16c2b89b7894459146c67995/docs/architecture/model-evolution.md#retire-and-restore-definitions) and the [reader regression cases](https://github.com/matejpalenik/domain-kernel/blob/234380abd0d93d7b16c2b89b7894459146c67995/tests/integration/modeling/test_wire2.py#L799-L835).

## Requirements

For otherwise valid bundles, apply the following rules to the approval
history of the same definition. MUST has its [BCP 14](https://www.rfc-editor.org/rfc/rfc8174) meaning.

- **REQ-01 — Restoration.** When a retirement links the prior approval to the restored revision, the reader MUST accept the restored history.
- **REQ-02 — Missing retirement.** When the retirement explaining the gap is absent, the reader MUST reject the bundle.
- **REQ-03 — Mismatched retirement.** When the intervening retirement refers to different prior content, the reader MUST reject the bundle.
- **REQ-04 — Ordinary revision.** When an approval directly follows its predecessor, the reader MUST accept the history without requiring a retirement.
- **REQ-05 — Preservation.** After reading either valid history, the serializer MUST reproduce the original canonical bytes.

## Program design

The receiving application calls `DomainModelBundle.deserialize(payload=...)`.
The reader checks the decisions carried in the file. The restored revision
refers back to the prior approval. The intervening retirement must explain
the gap for that same definition and content. The choice of private helpers
is open. Rejected files yield an `InvalidBundleError` without returning a
partially loaded model.

## Acceptance and verification

Use the warehouse's “product” history from the opening. For the two invalid
files, rebuild the surrounding file consistently so an unrelated integrity
check cannot reject it first. Compare the returned revision or the specific
diagnostic with this table.

| ID | Requirement | History in the file | Observation |
| --- | --- | --- | --- |
| AC-01 | REQ-01 | Approve at 1, retire at 2, restore at 3 | Opening succeeds. Looking up “product” returns revision 3. |
| AC-02 | REQ-02 | Remove the retirement and its reference from AC-01 | Opening fails with `InvalidBundleError` and `decision_lineage`. |
| AC-03 | REQ-03 | Bind the retirement in AC-01 to different content | Opening fails with `InvalidBundleError` and `retirement_binding`. |
| AC-04 | REQ-04 | Approve at 1, revise at 2 | Opening succeeds. Looking up “product” returns revision 2. |
| AC-05 | REQ-05 | Serialize the loaded bundles from AC-01 and AC-04 | Both outputs match their respective input files byte for byte. |

In a prepared checkout, run the focused integration tests.

```sh
uv run --locked --no-sync --offline pytest -q tests/integration/modeling/test_wire2.py -k 'prior_acceptance or restoration'
```

Record the revision, command, observations and GE-117 results per AC.
These diagnostics describe the regression fixtures. The checks exercise
the reader in a checkout. Installed package behavior and publication require
separate evidence in the parent work.

## Readiness and authority

Historical illustration only. It grants no implementation or release authority.
