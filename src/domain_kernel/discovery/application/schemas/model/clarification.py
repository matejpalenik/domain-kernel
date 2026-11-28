"""Discovery clarification."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.discovery.application.schemas.model.citation import _Citation
from domain_kernel.discovery.application.schemas.model.record import _Record
from domain_kernel.discovery.application.schemas.model.text import _Text


class Clarification(_Record):
    """An evidence-backed modeling question for expert review."""

    text: _Text
    citations: Annotated[list[_Citation], Field(min_length=1)]
