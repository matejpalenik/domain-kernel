"""Discovery scope finding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.types.scope_finding_kind import _ScopeFindingKind


@dataclass(frozen=True, kw_only=True, slots=True)
class ScopeFinding:
    """A lexical warning with the original sentence and its issued citation."""

    claim_id: str
    kind: _ScopeFindingKind
    citation: int
    quote: str
    cue: str
