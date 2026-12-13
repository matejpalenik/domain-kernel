"""Read exact captured evidence for proposal extraction."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

    from domain_kernel.sources.domain.models import Evidence, EvidenceContent, SourceRevision


class ReadDiscoveryEvidence(Protocol, metaclass=ABCMeta):
    """Stream the evidence retained for one exact source revision."""

    @abstractmethod
    def __call__(
        self, *, revision: SourceRevision, pinned: Sequence[Evidence] | None = None
    ) -> AsyncIterator[EvidenceContent]:
        """Read all captured citations or the subset pinned by the original run."""
        ...
