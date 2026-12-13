"""Discovery entry."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, PrivateAttr

from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.evidence.witness import Witness
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record
from domain_kernel.discovery.application.value_objects.verified_spans import _VerifiedSpans

__all__ = ["_Entry"]


class _Entry(_Record):
    """A named draft entry linked to issued questions and exact witnesses."""

    name: _Name
    witnesses: Annotated[list[Witness], Field(min_length=1, max_length=6)]
    question_ids: list[_Text]
    _verified: _VerifiedSpans | None = PrivateAttr(default=None)

    @property
    def verified(self) -> _VerifiedSpans | None:
        """The exact spans and record roles resolved for this row."""
        return self._verified

    def attach_spans(self, *, verified: _VerifiedSpans) -> None:
        """Retain the verified span and role bindings on the admitted row."""
        self._verified = verified
