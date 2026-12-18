"""Commit to what the parser actually produced, independently of content retention."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.sources.domain.parsed_codec import part_value

if TYPE_CHECKING:
    from collections.abc import Iterable

    from domain_kernel.sources.domain.models import RetainedExcerpt, SourceProfile


def evidence_digest(*, profile: SourceProfile, excerpts: Iterable[RetainedExcerpt]) -> ContentHash:
    """Frame canonical coordinates, selected coverage and each typed citation in capture order."""
    source = profile.source
    digest = hashlib.sha256(b"domain-kernel/file-evidence/v1")

    def frame(content: bytes) -> None:
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)

    frame(
        RecordCodec.encode(
            value=(
                source.project_id,
                source.source_id,
                source.revision_id,
                profile.processing.fingerprint,
                tuple(profile.coverage),
            )
        )
    )
    for excerpt in excerpts:
        frame(RecordCodec.encode(value=excerpt.evidence.id))
        frame(CanonicalJson.encode(value=part_value(part=excerpt.part)))
    return ContentHash(value=f"sha256:{digest.hexdigest()}")
