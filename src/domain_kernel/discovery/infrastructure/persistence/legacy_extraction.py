"""Validate the independently selected evidence inputs of older standalone extractions."""

from __future__ import annotations

from dataclasses import replace
from itertools import product
from typing import TYPE_CHECKING, Final, final

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from collections.abc import Iterator

    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
    from domain_kernel.sources.domain.models import Evidence, SourceRevision


# Bound additional work when several independently read inputs have multiple
# historical processing profiles. Never exhaust an exponential search under a lock.
_MAX_REPLAY_BYTES: Final = 128 * 1024 * 1024

type _Capture = tuple[Evidence, ...]
type _Variant = tuple[bytes, _Capture]


@final
class LegacyExtraction:
    """Verify standalone drafts that only recorded an aggregate input fingerprint."""

    @staticmethod
    def _selections(variants: list[tuple[_Variant, ...]], /) -> Iterator[tuple[_Variant, ...]]:
        """Check isolated reprocessing before combinations of independent changes."""
        for position in (0, -1):
            base = tuple(history[position] for history in variants)
            for index, choices in enumerate(variants):
                for choice in choices:
                    if choice is not base[index]:
                        yield (*base[:index], choice, *base[index + 1 :])
        yield from product(*variants)

    @staticmethod
    def matches_capture(
        *, intent: ExtractionIntent, captures: dict[SourceRevision, list[_Capture]]
    ) -> bool:
        """Compare the original aggregate fingerprint without guessing a shared read time."""
        if not all(captures.values()):
            return False

        def matches(groups: tuple[_Capture, ...], /) -> bool:
            """Confirm the combined evidence through the original request encoder."""
            return intent.processing_fingerprint == DiscoveryIntent.fingerprint(
                request=intent, corpus=tuple(item for group in groups for item in group)
            )

        # Try the latest and original inventories before considering mixed snapshots.
        if matches(tuple(values[0] for values in captures.values())):
            return True
        if all(len(values) == 1 for values in captures.values()):
            return False
        if matches(tuple(values[-1] for values in captures.values())):
            return True

        # Project each capture once. Canonical arrays have no inter-element whitespace.
        # Confirm a match through the normal application encoder as well.
        def array(items: tuple[object, ...], /) -> bytes:
            """Retain the canonical elements without their surrounding array brackets."""
            return CanonicalJson.encode(value=RecordCodec.to_value(value=items))[1:-1]

        prefix = b"[" + array((intent.prompt, intent.context)) + b",["
        variants = [
            tuple((array(group), group) for group in history) for history in captures.values()
        ]
        remaining = _MAX_REPLAY_BYTES
        for selection in LegacyExtraction._selections(variants):
            remaining -= len(prefix) + sum(len(data) + 1 for data, _ in selection) + 1
            if remaining < 0:
                failure = StoredRecords.mismatch(
                    expected=DiscoveryDraft, identifier=intent.id.value
                )
                raise DatabaseCompatibilityError(
                    inspection=replace(
                        failure.inspection,
                        status="unavailable",
                        code="database_verification_limit",
                        recovery_guidance=(
                            "The legacy extraction has too many possible capture selections to "
                            "verify safely. Preserve the original. Check the original request "
                            "and captures on a private copy with the producing SDK."
                        ),
                    )
                )
            content = prefix + b",".join(data for data, _ in selection) + b"]]"
            if Hashing.hash_bytes(content=content).value == intent.processing_fingerprint:
                return matches(tuple(group for _, group in selection))
        return False
