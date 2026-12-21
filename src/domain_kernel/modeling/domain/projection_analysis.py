"""Report exact mapping support and consumer responsibilities for published shapes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.interchange import (
    ProjectionAssessment,
    ProjectionAvailability,
    ProjectionFinding,
    ProjectionRemedy,
    RepresentationSupport,
    ValidationResponsibility,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.value_objects.meaning_text import MeaningText
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.interchange import (
        MappingDescriptor,
        ProjectionFeature,
        ProjectionFormat,
        ProjectionLocation,
    )
    from domain_kernel.shared.diagnostics.issue import Issue
    from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )


def blocked_feature(
    *,
    location: ProjectionLocation,
    feature: ProjectionFeature,
    message: str,
) -> ProjectionFinding:
    """Explain an exact meaning that the selected mapping would lose."""
    return ProjectionFinding(
        location=location,
        feature=feature,
        representation=RepresentationSupport.UNSUPPORTED,
        validation=ValidationResponsibility.UNSUPPORTED,
        explanation=MeaningText(value=message),
        next_steps=(
            ProjectionRemedy.USE_COMPLETE_BUNDLE,
            ProjectionRemedy.AUTHOR_REVIEWED_DERIVATION,
        ),
    )


def host_feature(
    *,
    location: ProjectionLocation,
    feature: ProjectionFeature,
    message: str,
    obligation: ConsumerObligation,
) -> ProjectionFinding:
    """Carry an explicitly typed duty that requires the consuming application."""
    return ProjectionFinding(
        location=location,
        feature=feature,
        representation=RepresentationSupport.ANNOTATED,
        validation=ValidationResponsibility.HOST,
        explanation=MeaningText(value=message),
        obligations=(obligation,),
        next_steps=(ProjectionRemedy.ENFORCE_IN_HOST,),
    )


def make_assessment(  # noqa: PLR0913 - Bind the complete assessment and exact mapping inputs.
    *,
    model: ModelVersion,
    request: ProjectionFormat,
    availability: ProjectionAvailability,
    mapping: MappingDescriptor | None = None,
    findings: Sequence[ProjectionFinding] = (),
    issues: Sequence[Issue] = (),
    remedies: Sequence[ProjectionRemedy] = (),
    selected: tuple[PinnedDefinitionReference, ...] = (),
    omissions: tuple[str, ...] = (),
    metadata: bytes = b"{}",
) -> ProjectionAssessment:
    """Create a deterministic report bound to the exact analyzed inputs."""
    duties = tuple(dict.fromkeys(item for row in findings for item in row.obligations))
    next_steps = tuple(
        dict.fromkeys((*remedies, *(item for row in findings for item in row.next_steps)))
    )
    digest = Hashing.hash_json(
        value=RecordCodec.to_value(
            value=(
                "domain-kernel.projection-assessment.v2",
                metadata,
                model,
                request,
                availability,
                mapping,
                tuple(findings),
                duties,
                tuple(issues),
                next_steps,
            ),
        )
    )
    return ProjectionAssessment(
        model=model,
        request=request,
        availability=availability,
        mapping=mapping,
        findings=findings,
        consumer_obligations=duties,
        issues=issues,
        next_steps=next_steps,
        content_hash=digest,
        selected=selected,
        omissions=omissions,
        metadata=metadata,
    )
