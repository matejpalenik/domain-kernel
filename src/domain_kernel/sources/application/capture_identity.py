"""Commitments for a recorded receipt and for an outstanding original copy."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.audit_id import AuditId

if TYPE_CHECKING:
    from collections.abc import Iterable

    from domain_kernel.shared.domain.entities.artifact import Artifact
    from domain_kernel.sources.domain.models import IngestedSource, Source, SourceProfile


def capture_version(*, receipt: bytes, profile: bytes | None) -> str:
    """Identify both persisted parts, including an absent profile."""
    return Hashing.hash_json(
        value=(
            hashlib.sha256(receipt).hexdigest(),
            None if profile is None else hashlib.sha256(profile).hexdigest(),
        )
    ).value


def recorded_version(*, result: IngestedSource, profile: SourceProfile | None) -> str:
    """Reproduce the exact version from detached values at commit or replay."""
    return capture_version(
        receipt=RecordCodec.encode(value=result),
        profile=None if profile is None else RecordCodec.encode(value=profile),
    )


def copy_subject(
    *, source: Source, result: IngestedSource, profile: SourceProfile | None, artifact: Artifact
) -> str:
    """Identify what was reserved, independently of any later revision."""
    return Hashing.hash_bytes(
        content=RecordCodec.encode(value=(source, result, profile, artifact))
    ).value


def copy_event(*, subject: str, keys: Iterable[str]) -> AuditId:
    """Keep one opaque event identity for all aliases that reserved this copy."""
    digest = Hashing.hash_json(value=("source-copy-v1", subject, sorted(keys)))
    return AuditId(value="copy-1-" + digest.value)
