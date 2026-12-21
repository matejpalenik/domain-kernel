"""Materialize released dependencies through explicit operation-local readers."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol, final, runtime_checkable

from domain_kernel.bundles import require_valid_bundle
from domain_kernel.modeling.domain.dependencies import dependency_closure, dependency_definitions
from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )


class DependencyPins(Protocol, metaclass=ABCMeta):
    """Read one workspace's declared direct pins."""

    @abstractmethod
    async def pins(self, *, scope: ModelScope) -> tuple[ModelVersion, ...]:
        """Read ordered pins without loading their payloads."""


@runtime_checkable
class WritableDependencyPins(DependencyPins, Protocol, metaclass=ABCMeta):
    """Atomically replace one workspace's selected releases."""

    @abstractmethod
    async def replace(
        self,
        *,
        scope: ModelScope,
        before: Sequence[ModelVersion],
        after: Sequence[ModelVersion],
    ) -> None:
        """Replace only the inspected direct pin set in the active transaction."""


class ExactReleaseReader(Protocol, metaclass=ABCMeta):
    """Retrieve one registered archive by its scope and exact version."""

    @abstractmethod
    async def bundle(self, *, scope: ModelScope, version: str) -> DomainModelBundle:
        """Return the requested release or signal that the release is unavailable."""


@final
class PublishedDependencies:
    """Load a complete dependency closure inside the calling operation."""

    def __init__(self, *, pins: DependencyPins, releases: ExactReleaseReader) -> None:
        """Bind the source of selected pins and the exact release reader."""
        self._pins = pins
        self._releases = releases

    async def registered(self, *, pin: ModelVersion) -> DomainModelBundle:
        """Verify one exact release pin by scope, version and digest."""
        archive = await self._releases.bundle(scope=pin.scope, version=pin.version)
        if archive.model_version != pin:
            raise InvalidBundleError(
                issues=(
                    Issue(
                        code="dependency_pin",
                        path=("dependencies", pin.scope.model_id.value),
                        message="Select the exact version and digest of the dependency.",
                    ),
                ),
            )
        require_valid_bundle(bundle=archive)
        return archive

    async def materialize(
        self, *, scope: ModelScope, pins: Sequence[ModelVersion]
    ) -> tuple[DomainModelBundle, ...]:
        """Verify direct releases and require a compatible transitive closure."""
        if any(pin.scope.project_id != scope.project_id for pin in pins):
            raise ScopeMismatchError
        selected = [await self.registered(pin=pin) for pin in pins]
        _ = dependency_closure(scope=scope, bundles=selected)
        return tuple(selected)

    async def selected(self, *, scope: ModelScope) -> tuple[ModelVersion, ...]:
        """Read the current direct selection."""
        return await self._pins.pins(scope=scope)

    async def replace(
        self,
        *,
        scope: ModelScope,
        before: Sequence[ModelVersion],
        after: Sequence[ModelVersion],
    ) -> None:
        """Apply the verified transition within the calling review transaction."""
        if not isinstance(self._pins, WritableDependencyPins):
            raise MissingCapabilityError(message="Configure writable dependency selections")
        if await self.selected(scope=scope) != before:
            raise StaleStateError(message="Reload and inspect the current dependency pins")
        await self._pins.replace(scope=scope, before=before, after=after)

    async def definitions(
        self, *, scope: ModelScope
    ) -> dict[PinnedDefinitionReference, Definition]:
        """Read the current exact closure selected for workspace validation."""
        bundles = await self.materialize(scope=scope, pins=await self._pins.pins(scope=scope))
        return dependency_definitions(scope=scope, bundles=bundles)


@runtime_checkable
class DependencyTransaction(Protocol, metaclass=ABCMeta):
    """Optional exact-release capabilities inside an active transaction."""

    @property
    @abstractmethod
    def dependencies(self) -> PublishedDependencies:
        """Return the operation's materializer."""


async def materialize_dependencies(
    *,
    resolver: PublishedDependencies | None,
    scope: ModelScope,
    pins: Sequence[ModelVersion],
) -> tuple[DomainModelBundle, ...]:
    """Resolve declared pins, allowing ordinary workspaces on simpler hosts."""
    if not pins:
        return ()
    if resolver is None:
        raise MissingCapabilityError(message="Configure access to exact published dependencies")
    return await resolver.materialize(scope=scope, pins=pins)
