"""Translate an immutable published bundle into catalog columns."""

from __future__ import annotations

from typing import final

from domain_kernel.bundles import DomainModelBundle
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec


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
            "data": RecordCodec.encode(value=bundle, root_type=DomainModelBundle),
        }
