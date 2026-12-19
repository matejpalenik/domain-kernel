"""Translate detached audit records and their ordered effect rows."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.identifiers.model_id import ModelId
from domain_kernel.projects.domain.identifiers.project_id import ProjectId
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.types.audit_resource_id import AUDIT_RESOURCE_TYPES
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.identifiers.audit_id import AuditId
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from domain_kernel.shared.domain.types.audit_resource_id import AuditResourceId


_RESOURCE_TYPES: dict[str, type[AuditResourceId]] = {
    identity.__name__: identity for identity in AUDIT_RESOURCE_TYPES
}


@final
class AuditRecordMapper:
    """Translate detached audit records and their ordered effect rows."""

    @staticmethod
    def to_row(*, record: AuditRecord) -> AuditRow:
        """Build the event row with its normalized timestamp and scope."""
        return AuditRow(
            id=record.id.value,
            project_id=record.project_id.value,
            model_id=record.model_id.value if record.model_id is not None else None,
            action=record.action.value,
            outcome=record.outcome.value,
            actor=record.actor,
            recorded_at=record.recorded_at.astimezone(UTC).isoformat(),
            reason=record.reason,
            parent_id=record.parent_id.value if record.parent_id is not None else None,
        )

    @staticmethod
    def effect_rows(
        *,
        event: int,
        group: str,
        effects: Sequence[AuditResource | Artifact],
    ) -> Iterable[EffectRow]:
        """Validate and encode ordered before and after effects for the event row."""
        for position, effect in enumerate(effects):
            if isinstance(effect, Artifact):
                yield EffectRow(
                    event=event,
                    group=group,
                    position=position,
                    kind="artifact-record",
                    identity=RecordCodec.encode(value=effect).decode("utf-8"),
                    content_hash=effect.content_hash.value,
                    store=effect.store,
                    provider_version=effect.provider_version,
                )
            else:
                yield EffectRow(
                    event=event,
                    group=group,
                    position=position,
                    kind=type(effect.resource_id).__name__,
                    identity=effect.resource_id.value,
                    revision=effect.revision,
                    content_hash=effect.content_hash.value,
                )

    @staticmethod
    def _load_effect(
        *, row: EffectRow, project_id: ProjectId, model_id: ModelId | None
    ) -> AuditResource | Artifact:
        """Restore an encoded effect of the declared durable kind."""
        StoredRecords.check_effect(row=row)
        if row.kind == "artifact-record":
            return StoredRecords.decode(
                content=row.identity,
                expected=Artifact,
                key=RecordKey(
                    identifier=row.event,
                    project_id=project_id.value,
                    model_id=model_id.value if model_id is not None else None,
                    related_id=row.store,
                    version=row.provider_version,
                    fingerprint=row.content_hash,
                ),
            )

        content_hash = ContentHash(value=row.content_hash)
        if row.kind == "artifact":
            if row.store is None:
                raise ValueError("Stored audit artifact lacks a destination")

            return Artifact(
                project_id=project_id,
                model_id=model_id,
                content_hash=content_hash,
                store=row.store,
                key=row.identity,
                provider_version=row.provider_version,
            )

        return AuditResource(
            resource_id=_RESOURCE_TYPES[row.kind](value=row.identity),
            revision=row.revision,
            content_hash=content_hash,
        )

    @staticmethod
    def from_row(*, row: AuditRow, effects: Sequence[EffectRow]) -> AuditRecord:
        """Reconstruct the detached event and preserve its effect order."""
        with catalog_values():
            project_id = ProjectId(value=row.project_id)
            model_id = ModelId(value=row.model_id) if row.model_id is not None else None

            groups: dict[str, list[AuditResource | Artifact]] = defaultdict(list)

            for effect in effects:
                groups[effect.group].append(
                    AuditRecordMapper._load_effect(
                        row=effect, project_id=project_id, model_id=model_id
                    )
                )

            intent = groups.get("intent", [])
            requested = intent[0] if intent else None
            if requested is not None and (type(requested) is not Artifact or len(intent) != 1):
                raise ValueError("Stored audit write intent must have exactly one destination")

            return AuditRecord(
                id=AuditId(value=row.id),
                project_id=project_id,
                model_id=model_id,
                action=AuditAction(row.action),
                outcome=AuditOutcome(row.outcome),
                actor=row.actor,
                recorded_at=datetime.fromisoformat(row.recorded_at),
                reason=row.reason,
                parent_id=AuditId(value=row.parent_id) if row.parent_id is not None else None,
                requested_artifact=requested,
                before=groups["before"],
                after=groups["after"],
            )
