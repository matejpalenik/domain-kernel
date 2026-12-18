"""Account for one assigned question and its associated proposals and gaps."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.enums.answer_status import AnswerStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryAnswer:
    """Account for one assigned question and its associated proposals and gaps."""

    question_id: str
    status: AnswerStatus
    reason: str
    proposal_keys: tuple[str, ...] = ()
    gap_ids: tuple[str, ...] = ()
