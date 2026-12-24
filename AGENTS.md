# Engineering conventions

Domain Kernel is an Apache-2.0 embeddable Python SDK, with a Python 3.13 minimum.
The package lives in `src/domain_kernel`; keep its PEP 561 `py.typed` marker.
Use implicit namespace packages for component and layer directories. Retain the
existing package-root `__init__.py` for the public SDK entry point.
Keep the core lightweight and optional adapter dependencies in named runtime extras.
SQLite is built in; PostgreSQL uses the `postgres` extra. Keep database imports
lazy so public and domain imports do not load persistence adapters.
Use typed discovery and reconciliation contracts. Keep filesystem, model-provider,
and adapter I/O at the boundaries.

## Agent skills

For design, implementation, refactoring, review, debugging and verification, apply
[general engineering standards](.agents/skills/general-engineering-standards/SKILL.md).
Add [Python standards](.agents/skills/python-engineering-standards/SKILL.md) for
Python and [TypeScript standards](.agents/skills/typescript-engineering-standards/SKILL.md)
for TypeScript and TSX, including documentation tooling. For mixed changes, apply
each to its own files. Read only the references needed for the task.

Follow the authorized task, then project requirements and supported contracts,
then established conventions in the affected code, then shared defaults.
Report conflicts. Keep the ten shared skills identical to the
[catalog revision](https://github.com/matejpalenik/skills/tree/7ae6ce21b33b2c57e860cc63b6a068083742dcd5155faaf89a1cdebf2e4584e0/skills).
Update that link with the generated [content hashes](skills-lock.json) when
refreshing the catalog. Repository skills supply Domain Kernel procedures and
the GitHub issue standard.

[Architecture](ARCHITECTURE.md) explains system design and cross-cutting
decisions. Use the [contract index](docs/architecture/README.md) to open only
the chapter that owns the behavior you are changing. For dependency direction
start with [component ownership](docs/architecture/components-and-ownership.md).
For transactions or recovery use [persistence](docs/architecture/persistence-and-reliability.md).
Preserve the SDK's single public package root and internal imports from defining
modules. Keep detached results and explicit version checks on guarded writes.
Use the existing session and transaction boundaries when applying the shared
persistence rules. Confirm implementation status in code and
[owning tests](.agents/skills/domain-kernel-testing/references/verification-map.md).
Commit, publish, or change GitHub state only with user authorization.

Select additional skills by task. Routine changes need only the applicable ones.

| Task | Shared method or project extension |
|---|---|
| Draft, refine or review an implementation issue for agent readiness | [GitHub Issue Engineering Standard](.agents/skills/github-issue-engineering-standards/SKILL.md) |
| Resolve a design decision, migration or interface change | [Technical design](.agents/skills/technical-design/SKILL.md) |
| Investigate a defect with an uncertain cause | [Debugging](.agents/skills/debugging/SKILL.md) |
| Develop behavior with TDD or select SDK, database, package or notebook checks | [Domain Kernel testing](.agents/skills/domain-kernel-testing/SKILL.md) |
| Exercise a consumer journey and verify its effects | [Application verification](.agents/skills/application-verification/SKILL.md) |
| Test an invariant over generated inputs or operation sequences | [Property-based verification](.agents/skills/property-based-verification/SKILL.md) |
| Prove a property or check a bounded model against a critical ordering | [Formal verification](.agents/skills/formal-verification/SKILL.md) |
| Write or review maintainer-facing Markdown | [Domain Kernel maintainer documentation](.agents/skills/domain-kernel-maintainer-docs/SKILL.md) |
| Store or retrieve designs, findings, evidence or handoffs | [Engineering artifact management](.agents/skills/engineering-artifact-management/SKILL.md) |
| Record engineering feedback when explicitly requested or enabled | [Engineering feedback](.agents/skills/engineering-feedback/SKILL.md) |

Use the existing architecture chapters for maintained contracts, `docs/evidence/`
for repository evidence and ignored `local/` for temporary work. Feedback capture
is off by default. Installation grants no permission to record or share feedback.

### Supporting guidance

- Use [issue tracker guidance](docs/agents/issue-tracker.md) for issues, specs, tickets, and blockers.
- Use [triage labels](docs/agents/triage-labels.md) when reading or applying a triage state.
- Use [domain docs guidance](docs/agents/domain.md) when exploring or changing the domain model.

## Implementation and verification

Use explicit keyword arguments in Python documentation and examples. New SDK
parameters must be keyword-only, apart from implicit `self`/`cls` receivers.
Identifier value objects may accept their single value positionally or by keyword.
For positional-only Python helpers, use an equivalent construct rather than inventing
unsupported keyword arguments.

Use uv exclusively for Python dependencies. Use pnpm exclusively for website and
JavaScript tooling dependencies, with the committed pnpm lockfile and frozen
installs during checks. Node and pnpm are pinned in `mise.toml` and the private
workspace manifest. Turbo root tasks preserve the Python package layout.
Change Python dependencies with `uv add` or
`uv remove`, and include `pyproject.toml` and `uv.lock` together in commits.
Never hand-edit the lockfile or update it during checks or releases.
Keep the seven-day registry dependency cooldown in `tool.uv.exclude-newer` and
Dependabot. Do not bypass it with command-line, environment, package or index
overrides without a documented, reviewed security exception; see `SECURITY.md`.
Keep GitHub Actions pinned to full commit SHAs. After changing action references,
regenerate `.github/workflows/actions.lock` with `gh actions-lock --no-narrow`
and verify it with `gh actions-lock --verify --no-narrow`. Never hand-edit that
lockfile. Changes to repository protection definitions require applying them to
GitHub as described in `.github/security-settings.md`.

Choose checks for the area you changed. See [CONTRIBUTING.md](CONTRIBUTING.md#3-run-the-quality-checks)
for the full contribution checks.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --group notebook --extra ontology --extra s3 --extra sharepoint --extra documents basedpyright
uv run --locked pytest -m "not integration"
uv run --locked pre-commit run --all-files
uv run --locked pytest --cov --cov-report=term-missing
uv build --no-sources
```

Ruff is the sole Python linter and formatter. ESLint, TypeScript and scoped Prettier
checks own website code and JavaScript tooling. Keep pre-commit as the single hook
manager; Commitizen and commitlint own Conventional Commit creation and validation.
BasedPyright checks `src/`, `tests/`, `development/` and `benchmarks/`
with all diagnostics. Annotate public APIs and test signatures explicitly.
Fix diagnostics at their cause. Any necessary exception must be narrow and
documented; do not add `Any`, casts, baselines, or blanket suppressions to pass.
Group tests by owning slice and, where useful, layer within `tests/unit` and
`tests/integration`. Mark integration tests `integration` so hooks remain fast.
CI's full suite collects both. If an integration test needs an extra, install
that extra explicitly in CI; do not make it a core dependency.

Keep generated distributions, coverage reports, and SBOMs out of Git.

Website development and manual Pages publication follow `docs/documentation.md`.
Use `pnpm check`, or its `check:sdk`, `check:notebook` and `check:docs` subsets.
Python setup is a shared prerequisite; parallel tasks must not resynchronize the
environment. Keep remote Turbo caching disabled and security/release checks uncached.
Never publish documentation on ordinary pushes, PRs, schedules or SDK tags.
Keep generated reference/site assets outside Git and Python distributions.
The notebook remains canonical and simulated results must remain visibly labelled.
