"""Discovery orientation."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.focus import _Focus
from domain_kernel.discovery.application.schemas.compact.vocabulary import _Vocabulary

__all__ = ["_Orientation"]


class _Orientation(_Vocabulary):
    """The initial vocabulary and passage leads for each modeling question."""

    focus: list[_Focus]
