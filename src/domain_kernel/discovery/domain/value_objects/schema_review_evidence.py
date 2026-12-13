"""Discovery schema review evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import date

    from domain_kernel.discovery.domain.value_objects.competency_question import CompetencyQuestion
    from domain_kernel.discovery.domain.value_objects.discovery_source_context import (
        DiscoverySourceContext,
    )
    from domain_kernel.discovery.domain.value_objects.schema_observation import SchemaObservation


@dataclass(frozen=True, kw_only=True)
class SchemaReviewEvidence:
    """Scope and source witnesses shown next to one discovery review decision."""

    questions: tuple[CompetencyQuestion, ...]
    observations: tuple[SchemaObservation, ...]
    source_context: tuple[DiscoverySourceContext, ...]
    as_of: date | None
    rationale: str
