"""Expose the Docling track source fields used during mapping."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = ["_TrackSource"]


@runtime_checkable
class _TrackSource(Protocol):
    """Expose the Docling track source fields used during mapping."""

    @property
    def start_time(self) -> float:
        """Expose the provider start time."""
        ...

    @property
    def end_time(self) -> float:
        """Expose the provider end time."""
        ...
