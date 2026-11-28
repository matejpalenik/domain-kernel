"""Discovery repair receipt."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Self

from pydantic import ConfigDict

from domain_kernel.discovery.application.schemas.model.record import _Record

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft

__all__ = ["_RepairReceipt"]


class _RepairReceipt(_Record):
    """The repair cycle last captured in a persisted discovery draft."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", strict=True)
    repair_cycle: int = -1

    @classmethod
    def reopen(cls, *, draft: DiscoveryDraft) -> Self:
        """Restore the repair receipt captured in an existing discovery draft."""
        return cls.model_validate_json(draft.schema_review_receipt or "{}")
