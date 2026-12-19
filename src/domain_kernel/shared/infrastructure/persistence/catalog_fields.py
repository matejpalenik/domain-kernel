"""Validate catalog discriminators and timestamps before constructing SDK values."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from domain_kernel.diagnostics import DatabaseCompatibilityError, DatabaseInspection

if TYPE_CHECKING:
    from collections.abc import Generator


def incompatible(
    *,
    reason: str,
    schema: str | None = None,
    family: str | None = None,
    version: int | None = None,
    generation: str | None = None,
) -> DatabaseInspection:
    """Keep arbitrary file contents, paths and SQL out of diagnostics."""
    return DatabaseInspection(
        status="incompatible",
        code="database_format",
        schema_version=schema,
        generation=generation,
        record_family=family,
        record_version=version,
        recovery_guidance=(
            f"{reason} Preserve the original. Use the matching SDK on a private copy "
            "to recover or export historical records."
        ),
    )


@contextmanager
def catalog_values() -> Generator[None]:
    """Translate malformed relational fields at the same boundary as payload failures."""
    try:
        yield
    except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError):
        raise DatabaseCompatibilityError(
            inspection=incompatible(reason="Stored catalog metadata is incompatible.")
        ) from None
