# Capacity Pool — Illustrative Property Tests

These small examples use a fixed capacity of 100 integer units. Reserving or
releasing a positive integer is permitted when it preserves the range 0–100.
A rejected operation raises the stated semantic error and leaves reserved units
unchanged. The tests derive their expected values from this contract, not from
private state or the implementation's constants. These are teaching fixtures,
not a proposed production domain or a requirement to use this numeric range.
The numeric model does not exercise transactions, persistence, or concurrency.
The tiny fixture omits production error metadata and package layout; it does not
change the engineering standards for real projects.

- `typescript/`: Vitest and fast-check (stable 4.x API); local ESM imports for
  the self-contained fixture. Follow the actual project's configured aliases.
- `python/`: Python 3.12 or newer (for `typing.override`), pytest and Hypothesis (6.x API); standalone local example imports.
  Use the actual project's installed package imports for normal tests.

To try an example, copy the corresponding two files to an isolated scratch
project using compatible versions and its normal package manager and test
runner. Install only the required test dependencies. For example, in a
configured Vitest project run `pnpm exec vitest run capacity-pool.test.ts`.
In a configured Python project run `uv run --locked pytest test_capacity_pool.py`
(or its existing pytest command). Do not copy the fixture into production or
install these dependencies merely to run a different repository's tests.
