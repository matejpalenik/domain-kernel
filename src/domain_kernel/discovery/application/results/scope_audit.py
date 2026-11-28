"""Discovery scope audit."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.scope_corroboration import (
        ScopeCorroboration,
    )
    from domain_kernel.discovery.application.value_objects.scope_finding import ScopeFinding


@dataclass(frozen=True, kw_only=True, slots=True)
class ScopeAudit:
    """Counts and review findings for the versioned observation policy."""

    version: str
    relationships_checked: int
    findings: tuple[ScopeFinding, ...]
    corroborations: tuple[ScopeCorroboration, ...]
