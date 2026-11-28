"""Discovery discovery coverage."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.value_objects.discovery_window import DiscoveryWindow
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.sources.domain.models import Evidence, SourceRevision


@dataclass(frozen=True, kw_only=True)
class DiscoveryCoverage:
    """Completed and outstanding omission windows for one exact source revision."""

    source: SourceRevision
    windows: tuple[DiscoveryWindow, ...]

    def __post_init__(self) -> None:
        """Reject source substitutions and overlapping windows."""
        RuntimeTypeValidation.require_exact(
            value=self.source, expected=SourceRevision, field="Coverage source"
        )
        windows = SequenceValidation.snapshot_sequence(
            items=self.windows, item_type=DiscoveryWindow, field="Coverage windows"
        )
        end_by_evidence: dict[Evidence, int] = {}
        for window in sorted(windows, key=lambda item: item.start):
            if window.evidence.source != self.source or window.start < end_by_evidence.get(
                window.evidence, 0
            ):
                raise ValueError("Use disjoint windows from the exact coverage source.")

            end_by_evidence[window.evidence] = window.end

        object.__setattr__(self, "windows", windows)

    @property
    def completed(self) -> tuple[DiscoveryWindow, ...]:
        """Return the windows with complete responses."""
        return tuple(window for window in self.windows if window.completed)

    @property
    def deferred(self) -> tuple[DiscoveryWindow, ...]:
        """Return the original spans eligible for continuation."""
        return tuple(window for window in self.windows if not window.completed)

    @property
    def has_deferred(self) -> bool:
        """Return whether any omission work remains."""
        return bool(self.deferred)
