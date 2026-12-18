"""An exact one-based typed coordinate in an issued table."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.sources.domain.parsed import CellValue


@dataclass(frozen=True, slots=True, kw_only=True)
class CellClaim:
    """An exact one-based typed coordinate in an issued table."""

    row: int
    column: int
    value: CellValue = field(repr=False)
