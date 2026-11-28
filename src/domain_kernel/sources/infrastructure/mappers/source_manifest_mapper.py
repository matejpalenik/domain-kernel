"""Translate source manifests and their retained entry links into rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.sources.infrastructure.rows.manifest_entry_row import _ManifestEntryRow
from domain_kernel.sources.infrastructure.rows.manifest_row import _ManifestRow

if TYPE_CHECKING:
    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.sources.domain.identifiers.source_manifest_id import SourceManifestId


@final
class SourceManifestMapper:
    """Translate source manifests and their retained entry links into rows."""

    @staticmethod
    def to_row(
        *, project_id: ProjectId, identifier: SourceManifestId, content: bytes
    ) -> _ManifestRow:
        """Build the row containing the exact captured manifest."""
        return _ManifestRow(project_id=project_id.value, identity=identifier.value, data=content)

    @staticmethod
    def entry_row(
        *, project_id: ProjectId, key: str, identifier: SourceManifestId
    ) -> _ManifestEntryRow:
        """Build one manifest membership row for the supplied source key."""
        return _ManifestEntryRow(project_id=project_id.value, key=key, manifest_id=identifier.value)
