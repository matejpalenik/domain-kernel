"""Discovery scope corroboration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.scope_finding import ScopeFinding


@dataclass(frozen=True, kw_only=True, slots=True)
class ScopeCorroboration:
    """A warning cleared by another exact quote in the same cited passage."""

    finding: ScopeFinding
    corroborating_quote: str
