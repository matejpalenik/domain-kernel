# [Application] Verification Guide

**Target:** [Application, supported interfaces and environments]
**Last assessed:** [Revision, environment, executed journeys and results; identify unverified portions]

## Start and prepare

[Exact working directory, supported startup commands, prerequisites, configuration,
migrations, seed data, and authorized test identity. Reference secret locations,
never include values. State which resources the run creates or reuses.]

## Doctor and readiness

[Read-only command(s) and required observations: instance identity/build, target,
service readiness, dependency and authentication readiness. State what to do on failure.]

## Drive

[Existing test or supported interface commands, required fixtures, bounded waits,
and relevant selectors/routes/arguments. Link the journey index.]

| Journey | Required behavior | Recipe or existing test | Last relevant verification |
|---|---|---|---|
| [ID] | [Outcome] | [Path or command] | [Revision/result or unverified] |

## Evidence

[How to capture action, resulting state, side effects, and errors; output location
and redaction. Include reproducible invocation.]

## Cleanup

[Owned resource identifiers, exact cleanup commands, failure/cancellation recovery,
and checks that evidence survives. Shared resource restrictions.]

## Limitations

[Unverified environments or journeys, mocked boundaries, prerequisites and known gaps.]
