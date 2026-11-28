"""Discovery discovery source context."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.types.source_role import SourceRole


@dataclass(frozen=True, kw_only=True)
class DiscoverySourceContext:
    """Caller-attested applicability of one ingested revision."""

    revision: SourceRevision
    role: SourceRole = "unknown"
    owner: str | None = None
    effective_from: date | None = None
    effective_until: date | None = None
    supersedes: SourceRevision | None = None

    def __post_init__(self) -> None:
        """Check attributed identity and effective period."""
        RuntimeTypeValidation.require_exact(
            value=self.revision, expected=SourceRevision, field="Source revision"
        )
        if self.role not in ("policy", "observed_practice", "template", "reference", "unknown"):
            raise ValueError("Choose a supported role for the source revision.")

        if self.owner is not None:
            TextValidation.require_text(value=self.owner, field="Source owner")

        for value in (self.effective_from, self.effective_until):
            if value is not None:
                RuntimeTypeValidation.require_exact(
                    value=value, expected=date, field="Source effective date"
                )

        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until < self.effective_from
        ):
            raise ValueError("Use an ordered effective period.")

        if self.supersedes is not None:
            RuntimeTypeValidation.require_exact(
                value=self.supersedes, expected=SourceRevision, field="Superseded revision"
            )
            if (
                self.supersedes == self.revision
                or self.supersedes.project_id != self.revision.project_id
            ):
                raise ValueError("Use a different superseded revision in this project.")
