"""Discovery verified alias."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.alias import Alias
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor


class VerifiedAlias(Alias):
    """The accepted draft decision and its original source witness."""

    identity_witness: Anchor
