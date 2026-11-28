"""Discovery concept."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.discovery.application.schemas.model.citation import _Citation
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record
from domain_kernel.discovery.application.schemas.model.text import _Text


class Concept(_Record):
    """A proposed reusable concept and the source passages supporting it."""

    name: _Name
    display_name: _Text
    meaning: _Text
    citations: Annotated[list[_Citation], Field(min_length=1)]
