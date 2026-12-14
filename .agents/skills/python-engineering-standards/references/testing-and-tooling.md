# Documentation, Testing and Developer Tooling

Apply the general testing/verification and agent-workflow references (GE-084/089–096/098/105/117). Existing project tools, commands, runtime support and conventions take precedence; do not migrate or weaken checks outside the authorized scope. The following are greenfield defaults, not mandates to add every tool/dependency to every project.

## PY-26 — Intent-focused Google-style Docstrings

### Requirements

Documentation SHOULD use Google-style docstrings with concise imperative summaries and non-obvious guarantees, constraints, responsibilities and rationale. Include `Args`, `Returns` or `Yields` where needed, and `Raises` for contractual failures. Do not repeat names or annotations. Trivial methods need no redundant docstrings. Explain rationale in comments, follow project documentation formats and describe only enforced guarantees.

```python
class BankAccount:
    def withdraw(self, amount: Money) -> None:
        """Withdraw funds without violating the account's credit limit.

        Raises:
            InsufficientFundsError: The resulting balance would exceed
                the authorized overdraft.
        """
        self._ensure_can_withdraw(amount)
        self._balance -= amount
```

Apply GE-119 to technical documentation. Use PEP 257 as informative guidance for docstring conventions while preserving Google-style sections and project formats.

### References

- [PEP 257](https://peps.python.org/pep-0257/) — informative; does not replace Google-style docstrings.

## PY-27 — Strict Static Analysis

### Requirements

Greenfield projects SHOULD use Pyright strict mode. Type-check production and tests in CI. Preserve existing checker and settings, including Mypy, unless migration is authorized; dual checkers are unnecessary.

Prohibit explicit `Any`, unsafe casts, broad ignores and implicit dynamic escape hatches by default. Use `object` with validation or narrowing for untrusted input, typed adapters or stubs for untyped dependencies, and narrow justified exceptions. Document diagnostic-specific suppressions and their reason, using supported scoped syntax such as `# pyright: ignore[reportArgumentType]`.

Correct underlying failures rather than suppress them. Enforce explicit overrides, exhaustiveness and strong signatures through relevant diagnostics. Production `assert` is not a narrowing mechanism.

## PY-28 — Ruff Lint and Format

### Requirements

Projects SHOULD use Ruff for linting, formatting, and import sorting, and Pyright for type checking. Configure through `pyproject.toml`: four-space indentation, preferred line length 88, double quotes, formatter-managed trailing commas, LF and final newline, subject to project and framework conventions.

Apply safe automatic fixes by default and review the diff. Select compatible rule groups and scoped exceptions; do not weaken existing checks or enable every rule indiscriminately. Follow PY-16 import grouping and enforce production assertion prohibition (S101), with scoped test exceptions (PY-44). Align test and fixture naming with project conventions.

Illustrative greenfield configuration (adapt Python version, source paths, checker/linter versions and existing project conventions):

```toml
[tool.pyright]
typeCheckingMode = "strict"
include = ["src", "tests"]
reportImplicitOverride = "error"
reportUnnecessaryTypeIgnoreComment = "error"

[tool.ruff]
line-length = 88
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "I", "UP", "B", "SIM", "N", "ANN", "S", "RUF"]

[tool.ruff.lint.per-file-ignores]
"tests/**/*.py" = ["S101"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
line-ending = "lf"
```

The rule selection is illustrative, not a mandatory configuration; confirm compatible rules with installed versions. Configure the project's declared runtime/version in tooling. The 88-column limit is a formatting target, not a reason to require awkward string splits; tune rules and import sections to requirements without hiding defects.

Existing tests outside `tests/` may need explicitly scoped exceptions rather than a global S101 disable. CI MUST check supported source and test paths.

Use PEP 8 as informative guidance; the selected Ruff settings and project conventions remain authoritative. Do not change the 88-column preference to the PEP 8 default or introduce a competing formatter to claim conformance.

### References

- [PEP 8](https://peps.python.org/pep-0008/) — informative, including project consistency guidance.

## PY-29 — Native Test Functions and OO Support

### Requirements

Tests SHOULD use standalone test functions and classes for cohesive grouping. Test functions and framework fixtures are OOP exceptions. Keep support code object-oriented through cohesive static fixture factories, complex-input builders, protocol-based fakes and named helpers.

Use valid domain construction, independent deterministic data, explicit clocks and IDs, and blank lines between Arrange, Act and Assert. Use present-tense behavior names without a redundant `should` prefix. Native `assert` and `pytest.raises` are permitted for verification. Avoid unnecessary inheritance, private-member mocks, shared mutable state and invariant bypasses. Use native test facilities without wrapper classes.

Follow existing test organization, naming and frameworks.

```python
def test_deposit_increases_balance() -> None:
    account = BankAccountFixture.create(balance=MoneyFixture.euros(100))
    amount = MoneyFixture.euros(50)

    account.deposit(amount)

    assert account.balance == MoneyFixture.euros(150)
```

This test assumes project-defined fixtures and domain semantics. Fixtures use legitimate named construction paths, never silently modify private state. Parameterize equivalent behavior; separate distinct behaviors and avoid branching assertions. See GE-089–094.

## PY-30 — Pytest-centered Testing Toolchain

### Requirements

Greenfield unit and integration tests SHOULD use pytest. Add complementary tools only for the required capability; retain existing project tooling unless migration is authorized.

| Need | Preferred tool where appropriate |
|---|---|
| Async tests | pytest-asyncio or AnyIO, matching runtime |
| Property-based tests | Hypothesis |
| Actual infrastructure integration | Testcontainers |
| Coverage measurement | pytest-cov |
| HTTPX HTTP mocking | respx |
| Targeted mocks | unittest.mock |
| Browser E2E | Playwright |

Use real implementations/behavior fakes where feasible; verify real isolation, concurrency, persistence, provider and protocol guarantees with appropriate integration tests. Do not replace these with mocks and claim equivalent evidence. Use Hypothesis when useful for invariants, round trips, state transitions and nontrivial transformations; no speculative installation.

Test meaningful behavior, including failure and edge cases; numeric coverage is diagnostic unless the project has explicit thresholds. Do not impose an arbitrary universal threshold or invent pass results.

```python
from hypothesis import given
from hypothesis import strategies as st


@given(initial=st.integers(0, 100_000), deposit=st.integers(1, 100_000))
def test_deposit_increases_balance_by_amount(initial: int, deposit: int) -> None:
    account = BankAccountFixture.create(balance=MoneyFixture.euros(initial))

    account.deposit(MoneyFixture.euros(deposit))

    assert account.balance == MoneyFixture.euros(initial + deposit)
```

Illustrative domain assumptions include valid deposits over the generated range and no other account limit. Select strategies from requirements, not these example values. Test rejected transitions separately.

## PY-31 — Uv Package Management

### Requirements

Greenfield projects SHOULD use uv. Retain existing Poetry, pip, or other tooling unless migration is authorized. Use `pyproject.toml`, committed `uv.lock`, project-local `.venv`, `src` layout, dependency groups, explicit supported Python version and installed package imports. Do not install project dependencies globally or modify `sys.path` to resolve imports.

Build backend and runtime are project-specific. Use uv workspaces when the monorepo structure warrants them. Change lockfiles deliberately and verify CI and deployment use the intended runtime and dependencies. Avoid unrelated updates and unnecessary dependencies (GE-107).

Illustrative initialization and verification commands for a new packaged project (not a migration script):

```bash
uv init --package
uv add --dev pytest ruff pyright
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked pytest
```

Add Pydantic, Pydantic Settings, runtime dependencies and complementary test tools only when needed. For a CI pipeline install with `uv sync --locked` and execute project commands with the locked environment; adapt dependency group selection, package install mode and build/runtime constraints to the project. `uv run --locked` avoids silently modifying the lockfile.

Published package compatibility and deploy artifact production remain project-specific.

When declaring interoperable package or build metadata, follow the applicable Python Packaging Specifications for `pyproject.toml`, dependency specifiers, and dependency groups. Preserve uv and the project's supported build backend and lockfile policy.

Python distribution version identifiers and dependency specifiers MUST follow the applicable Python packaging version specification (PEP 440). A public API may use SemVer-compatible release semantics (GE-103), but package metadata must retain valid Python packaging syntax.

### References

- [Python Packaging Specifications](https://packaging.python.org/en/latest/specifications/) — adopted packaging interfaces.
- [Python version specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/) — normative for distribution metadata.


## Verification and Completion

Run applicable real checks; increase verification according to change risk (GE-105). Include relevant lint, format, static analysis, tests, contract drift, architecture and integration checks. Mechanical enforcement is preferred where practical (Ruff, Pyright, architecture tests/import analysis); Static analysis does not establish architectural intent or business invariants. Document skipped checks and why.

Report observed results and `COMPLETE` / `PARTIAL` / `BLOCKED` under GE-117. Do not declare success merely from passing format/type checks.
