"""Discovery discovery stage."""

from __future__ import annotations

from enum import StrEnum

from domain_kernel.discovery.application.policies.evidence import (
    schema_evidence_policy as schema_evidence,
)
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy


class DiscoveryStage(StrEnum):
    """Inference tasks that can use independent model settings."""

    EXTRACT = "extract"
    COVERAGE = "coverage"
    VERIFY = "verify"
    REPAIR = "repair"
    RECONCILE = "reconcile"
    ALIAS_PROOF = "alias_proof"
    ENDPOINTS = "endpoints"
    SELF_ACTION = "self_action"
    HELD_REPAIR = "held_repair"
    HELD_VERIFY = "held_verify"
    FOCUSED_OMISSIONS = "focused_omissions"
    SCHEMA_MAPPING = schema_evidence.MAPPING_STAGE
    SCHEMA_COMPACT_ORIENTATION = SchemaDiscoveryPolicy.COMPACT_ORIENTATION_STAGE
    SCHEMA_COMPACT_DRAFT = SchemaDiscoveryPolicy.COMPACT_DRAFT_STAGE
    SCHEMA_COMPACT_REPAIR = SchemaDiscoveryPolicy.COMPACT_REPAIR_STAGE
