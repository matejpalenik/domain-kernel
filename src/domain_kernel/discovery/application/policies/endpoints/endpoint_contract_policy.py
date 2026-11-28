"""Versioned discovery handoff and keyed endpoint verification schemas."""

from __future__ import annotations

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.shared.hashing import Hashing

VERSION = "evidence-bound-v2"
REPAIR_VERSION = "evidence-bound-v3"


VERIFY_ENDPOINTS = PromptLoader.read(name="endpoints/verify-binding.md")

MINING = PromptLoader.read(name="fragments/endpoint-mentions.md")


class EndpointContractPolicy:
    """Interpret the stable endpoint binding contract."""

    @staticmethod
    def approved_key(*, identity: str, revision: int) -> str:
        """Name an exact approved concept snapshot independently of its lookup name."""
        return "approved-" + Hashing.hash_json(value=(identity, revision)).value.removeprefix(
            "sha256:"
        )
