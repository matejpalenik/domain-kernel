# Packages, Filenames and Imports

Apply GE-012–018 and GE-085. Use role-based feature structures only where the project warrants them. Prefer one primary responsibility per file, colocate tightly coupled declarations, avoid generic catch-all files and create directories only as needed.

## PY-14 — Snake_case Modules and Role Suffixes

### Requirements

Package and module names SHOULD use snake_case with explicit underscore-separated architectural suffixes. Examples: `bank_account_aggregate.py`, `money_value_object.py`, `bank_account_command_service.py`, `postgres_bank_account_repository.py`. Do not transfer TypeScript's hyphen/dot syntax into importable modules. Framework-required names and existing established conventions take precedence. Choose role directories and suffixes that actually describe the code, not speculative patterns.

| Role | Example suffix |
|---|---|
| Entity / aggregate | `_entity.py` / `_aggregate.py` |
| Value object | `_value_object.py` |
| Service / repository / gateway | `_service.py` / `_repository.py` / `_gateway.py` |
| Mapper / factory / validator | `_mapper.py` / `_factory.py` / `_validator.py` |
| Event / handler / policy | `_event.py` / `_handler.py` / `_policy.py` |
| Controller / DTO | `_controller.py` / `_dto.py` |
| Configuration / related errors | `_configuration.py` / `_errors.py` |
| Protocol | Semantic responsibility, e.g. `_repository.py` |
| Test | `test_*.py` |

Illustrative packaged layout for a feature-oriented application:

```text
src/
└── product/
    ├── features/
    │   └── banking/
    │       ├── __init__.py
    │       ├── application/
    │       │   ├── ports/
    │       │   │   └── bank_account_repository.py
    │       │   └── services/
    │       │       └── bank_account_command_service.py
    │       ├── domain/
    │       │   ├── aggregates/
    │       │   │   └── bank_account_aggregate.py
    │       │   └── value_objects/
    │       │       └── money_value_object.py
    │       └── infrastructure/
    │           └── repositories/
    │               └── postgres_bank_account_repository.py
    └── shared/
tests/
```

Ordinary package `__init__.py` files are omitted in the tree for brevity. The tree is an illustration, not a required project scaffold. Use normal Python naming for classes, methods, members, constants and semantic type names. Follow framework conventions and GE-085/086.

## PY-15 — Explicit Public Package Interfaces

### Requirements

Feature packages MUST re-export supported declarations explicitly from their root `__init__.py` and declare `__all__` where feature boundaries exist. Other features import through that public interface; no cross-feature deep imports, wildcard imports or internal use of the feature's own public barrel. Within a feature import directly from the owning module.

Keep internal `__init__.py` files empty by default; no business logic or unnecessary import-time initialization. `__all__` declares intended exports, not runtime privacy. Package initialization still runs for submodule imports; avoid eager cycles with small, stable public contracts. Enforce boundaries with existing architecture checks or Import Linter where warranted.

The composition-root exception for construction of concrete implementations remains governed by GE-015/018.

```python
# product/features/repositories/__init__.py
from product.features.repositories.application.ports.repository_reader import (
    RepositoryReader,
)
from product.features.repositories.application.queries.get_repository_query import (
    GetRepositoryQuery,
)

__all__ = ["GetRepositoryQuery", "RepositoryReader"]
```

```python
# product/features/extraction/application/services/extraction_query_service.py
from product.features.repositories import GetRepositoryQuery, RepositoryReader
```

## PY-16 — Absolute Imports and Grouping

### Requirements

Imports MUST use absolute package-qualified names by default, through public feature contracts across boundaries and owning modules internally. Install the project into the environment and import via its package name; no manual `sys.path` manipulation or artificial runtime path aliases.

Group: standard library (future imports first where present), third-party packages, shared project modules, other features, current feature. Alphabetical within safe groups; respect required import-time ordering. Import aliases only for meaningful disambiguation or established convention.

Automate ordering with project tooling; use Ruff first/third-party grouping and custom sections where practical, rather than inventing incompatible sorting rules for each file. No duplicate or wildcard imports. Do not reorder meaningful registration/side-effect imports unsafely.

## PY-17 — Selective Type-only Imports

### Requirements

Purely static imports MAY use `TYPE_CHECKING` when it improves import cost or resolves a justified static-only dependency. Keep runtime imports for Pydantic fields, runtime-inspected framework annotations, base classes/protocol inheritance, `isinstance`, and other runtime uses. Choose postponed annotation evaluation mechanisms supported by the target runtime/checker; on older Python versions this may be `from __future__ import annotations`.

Deferred evaluation does not make a type imported only for checking available for runtime introspection. Never hide an architectural cycle with a typing guard; fix the dependency direction or design. Do not mechanically guard every annotation-only import.

```python
from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from product.features.repositories import RepositoryReader


class ExtractionService:
    def __init__(self, reader: RepositoryReader) -> None:
        self._reader: Final = reader
```

This example assumes no framework or dependency mechanism resolves the constructor annotations at runtime. Otherwise use ordinary runtime imports. Keep Pydantic schema field types resolvable.

## Review

Check the installed package import path, public exports, cycles and import-time effects; ensure boundary checks reflect actual feature architecture. Do not add unnecessary public packages or layers to a simple script/library. See [testing and tooling](testing-and-tooling.md) for uv and lint/type defaults.
