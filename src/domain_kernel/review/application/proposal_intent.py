"""The durable request coordinates of a single manual proposal."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.review.domain.models import ReviewCase
    from domain_kernel.shared.json_value import JsonValue


def proposal_intent(*, case: ReviewCase) -> JsonValue:
    """Exclude server-assigned identities and retain every caller-supplied field."""
    if case.kind is not CaseKind.PROPOSAL or case.version != 1 or len(case.definitions) != 1:
        raise ValueError("Expected the initial single-definition proposal")
    (draft,) = case.definitions
    return RecordCodec.to_value(
        value=(
            draft.name,
            draft.display_name,
            draft.meaning,
            draft.body,
            draft.aliases,
            draft.terminology,
            case.reason,
            *((draft.evidence,) if draft.evidence else ()),
            *((case.proposed_support,) if case.proposed_support is not None else ()),
        )
    )
