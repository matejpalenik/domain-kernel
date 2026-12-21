"""Bound attribution and the host's immutable request to authorize one effect."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.errors.coded_domain_error import CodedDomainError
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.text_validation import TextValidation

DEFAULT_ACTOR = "local:default"
PRIVATE = 0
NAMED = 1
AUTHORIZED = 2


class AuthorizationError(CodedDomainError):
    """The client or the host evidence cannot authorize the requested operation."""

    _error_code: ClassVar[str] = "authorization_required"

    def __init__(
        self, *, message: str = "Supply current host authorization for the inspected release."
    ) -> None:
        """Describe the corrective action without disclosing the grant."""
        super().__init__(message=message, retryable=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class Principal:
    """One host-attributed identity and one set of requirements per client."""

    actor: str = DEFAULT_ACTOR
    level: int = PRIVATE
    default_store: str = "artifacts"

    def __post_init__(self) -> None:
        """Fail before opening storage if explicit attribution is missing."""
        TextValidation.require_text(value=self.actor, field="Actor")
        if self.level >= NAMED and self.actor.strip() == DEFAULT_ACTOR:
            raise AuthorizationError(message="Bind a named actor when creating the client.")


DEFAULT_PRINCIPAL = Principal()


@dataclass(frozen=True, slots=True, kw_only=True)
class PublicationAuthorization:
    """Current host grant for a named publisher and one exact version and preparation."""

    id: str
    revision: int
    actor: str
    scope: ModelScope
    preparation_hash: ContentHash
    version: str
    policy_revision: int
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        """Require complete, well-typed host evidence before it can be recorded."""
        TextValidation.require_text(value=self.id, field="Assertion ID")
        TextValidation.require_text(value=self.version, field="Release version")
        _ = Principal(actor=self.actor, level=AUTHORIZED)
        if (
            type(self.scope) is not ModelScope
            or type(self.preparation_hash) is not ContentHash
            or type(self.revision) is not int
            or self.revision < 1
            or type(self.policy_revision) is not int
            or self.policy_revision < 1
            or (
                self.expires_at is not None
                and (type(self.expires_at) is not datetime or self.expires_at.utcoffset() is None)
            )
        ):
            raise AuthorizationError
