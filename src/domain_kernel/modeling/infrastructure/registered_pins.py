"""Check relational model pins against the releases they select."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Nullable, select

from domain_kernel.bundles import DomainModelBundle
from domain_kernel.modeling.infrastructure.mappers.published_bundle_mapper import (
    PublishedBundleMapper,
)
from domain_kernel.modeling.infrastructure.rows.baseline_row import _BaselineRow
from domain_kernel.modeling.infrastructure.rows.bundle_row import _BundleRow
from domain_kernel.modeling.infrastructure.rows.dependency_row import _DependencyRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy import Select

    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


def selected_releases[T: (_BaselineRow, _DependencyRow)](
    pin: type[T], /
) -> Select[T, _BundleRow | None]:
    """Keep broken selections visible to both ordinary and exhaustive readers."""
    return select(pin, Nullable(_BundleRow)).outerjoin(
        _BundleRow,
        (_BundleRow.project_id == pin.project_id)
        & (_BundleRow.model_id == pin.source_model_id)
        & (_BundleRow.version == pin.version),
    )


def registered_pin(
    pin: _BaselineRow | _DependencyRow, release: _BundleRow | None, /
) -> ModelVersion:
    """Return only the version of a matching canonical bundle."""
    if release is None:
        raise StoredRecords.mismatch(expected=DomainModelBundle, identifier=pin.source_model_id)
    version = PublishedBundleMapper.from_row(release).model_version
    if pin.content_hash != version.content_hash.value or pin.model_id == pin.source_model_id:
        raise StoredRecords.mismatch(
            expected=DomainModelBundle, identifier=release.id, content=release.data
        )
    return version
