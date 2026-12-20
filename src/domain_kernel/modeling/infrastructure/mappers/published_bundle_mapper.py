"""Translate an immutable published bundle into catalog columns."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.bundles import DomainModelBundle
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from domain_kernel.modeling.infrastructure.rows.bundle_row import _BundleRow


@final
class PublishedBundleMapper:
    """Translate an immutable published bundle into catalog columns."""

    @staticmethod
    def to_values(*, bundle: DomainModelBundle) -> dict[str, str | bytes]:
        """Return the release columns and the canonical bundle payload."""
        return {
            "project_id": bundle.scope.project_id.value,
            "model_id": bundle.scope.model_id.value,
            "id": bundle.id.value,
            "version": bundle.version,
            "publication_id": bundle.publication.id.value,
            "content_hash": bundle.content_hash.value,
            "data": RecordCodec.encode(value=bundle, root_type=DomainModelBundle),
        }

    @staticmethod
    def from_row(row: _BundleRow, /) -> DomainModelBundle:
        """Restore the exact release selected by the version catalog."""
        return StoredRecords.decode(
            content=row.data,
            expected=DomainModelBundle,
            key=RecordKey(
                project_id=row.project_id,
                model_id=row.model_id,
                identifier=row.id,
                version=row.version,
                related_id=row.publication_id,
                fingerprint=row.content_hash,
            ),
        )
