# Optional Control CLI Result Format

Use this format only if a maintained control interface needs structured output
and no suitable project result format exists. A `--json` invocation emits one
JSON object to stdout; send diagnostics to stderr. Keep secrets and raw auth
state out of the result. Evidence paths point to separately retained artifacts.

Illustrative successful result (values are examples, not observations):

```json
{
  "schemaVersion": 1,
  "runId": "test-run-42",
  "journeyId": "onboard-repository",
  "target": {
    "environment": "local-test",
    "revision": "example-revision"
  },
  "status": "PASS",
  "checks": [
    {
      "id": "snapshot-visible",
      "status": "PASS",
      "evidence": ["artifacts/test-run-42/snapshot-response.json"]
    }
  ],
  "cleanup": {
    "status": "PASS",
    "remainingResources": []
  },
  "limitations": []
}
```

Use journey statuses from AV-011. `checks` identifies individual observations;
`cleanup.status` records its independent outcome. For cleanup, use `NOT_APPLICABLE` when no resources require cleanup, `NOT_RUN`
when cleanup was not executed, and the appropriate observed status otherwise.
Explain omitted cleanup; do not claim it succeeded.
An overall `PASS` requires all required observations and applicable mandatory
cleanup to succeed. Example exit convention when no project convention exists:
`0` for successful verification, `1` for observed behavior failure, and `2` for
blocked, inconclusive, or otherwise unsuccessful execution (including cleanup
failure). Preserve established signal/exit conventions and document exceptions.
The result distinguishes actual failure from an unavailable prerequisite even
when they both produce nonzero exit codes. Do not add a custom schema engine
solely to emit this result. Validate the output contract with the project's
existing tools when another component consumes it.
