"""Discovery vocabulary."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.glossary_entry import _GlossaryEntry
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_Vocabulary"]


class _Vocabulary(_Record):
    """Source-backed terminology recovered from the orientation pass."""

    entries: Annotated[list[_GlossaryEntry], Field(max_length=32)]
