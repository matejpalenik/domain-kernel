"""Canonical idempotency inputs for preparing and authorizing releases."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.validation import VALIDATOR_FINGERPRINT
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.publications import Publication
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.json_value import JsonValue


def preparation_intent(*, scope: ModelScope, validator: str) -> JsonValue:
    """Keep the original core-only request and bind additional validators."""
    model = scope.model_id.value
    return model if validator == VALIDATOR_FINGERPRINT else (model, validator)


def release_intent(*, publication: Publication, version: str, reason: str) -> JsonValue:
    """Bind the exact reviewed preparation to the release version and reason."""
    return RecordCodec.to_value(value=(publication, version, reason))
