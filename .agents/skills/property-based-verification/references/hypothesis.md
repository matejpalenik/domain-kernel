# Python — Hypothesis

**Applicability:** Property-based tests in Python using Hypothesis.

Follow PBV-001 through PBV-010. When Python engineering standards are available,
apply PY-27/28/29/30/31 and the relevant domain and validation rules. Test
functions, decorators and framework callbacks are permitted. Use real validated
objects and native test assertions in tests; do not introduce assertions into
production code to implement business validation.

## Setup

Inspect `pyproject.toml`, supported Python version, dependency groups, lockfile,
runner, configuration, fixtures, and CI. If needed, add Hypothesis to the existing
project's test/development dependencies. For an existing uv project with a `dev`
group, for example:

```bash
uv add --dev hypothesis
uv run --locked pytest <test-file>
```

If the project uses a dedicated test group, target that group and include it in
its test command. For Poetry, pip-based requirements, or another manager, follow
the established dependency declaration and lock/constraint workflow. Do not use
a global install or migrate the project. Preserve pytest or unittest integration
as applicable; pytest is the greenfield preference under PY-30.

## Examples

Read the [example README](../assets/examples/README.md) and
[Python property tests](../assets/examples/python/test_capacity_pool.py).
The [example implementation](../assets/examples/python/capacity_pool.py) is a
teaching fixture. Import actual production behavior in a real project.

- Use `@given` with named strategies and `@example` for known boundary or regression
  values when useful. Construct correlated values with strategies rather than
  filtering large portions of the input domain.
- Create fresh state in the test body per generated case. A function-scoped pytest
  fixture is normally invoked once per test, not per generated example; use an
  appropriate factory/context manager instead of suppressing the health check.
- Use `RuleBasedStateMachine`, `@rule`, `@precondition`, and `@invariant` for useful
  dependent histories. Use the generated `TestCase` or runner-supported integration.
- Verify async behavior through a supported integration or an explicit test-owned
  event loop/runner; do not assume `@given` executes arbitrary async functions.
- Use project settings or named profiles when justified. Bound `max_examples` and
  `stateful_step_count` for expensive tests; diagnose deadlines and health checks
  rather than disabling them to pass. Keep the example database out of tracked
  source unless the project has an explicit, safe persistence policy.

## Reproduction

Capture the falsifying example, Hypothesis version, revision, runner command,
settings/profile, and relevant environment. Use the local example database to
replay failures. Preserve meaningful counterexamples as explicit examples or
ordinary regression tests. `@reproduce_failure` can temporarily replay a reported
version-specific blob when available; do not depend on that blob as a permanent
cross-version regression. A seed alone is not a permanent regression specification.

## References

- [Hypothesis quickstart](https://hypothesis.readthedocs.io/en/latest/quickstart.html).
- [Stateful tests](https://hypothesis.readthedocs.io/en/latest/stateful.html).
- [Configuring settings](https://hypothesis.readthedocs.io/en/latest/tutorial/settings.html).
- [Replaying failures](https://hypothesis.readthedocs.io/en/latest/tutorial/replaying-failures.html).
- [uv dependency management](https://docs.astral.sh/uv/concepts/projects/dependencies/) — where uv is already adopted.
