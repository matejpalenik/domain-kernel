"""Discovery progress callback."""

from __future__ import annotations

from collections.abc import Callable

from domain_kernel.discovery.domain.value_objects.discovery_progress import DiscoveryProgress

type ProgressCallback = Callable[[DiscoveryProgress], None]
