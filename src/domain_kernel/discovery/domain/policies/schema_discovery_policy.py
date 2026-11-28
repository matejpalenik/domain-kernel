"""Versioned limits and stage names for schema discovery."""

from typing import final


@final
class SchemaDiscoveryPolicy:
    """Define the persisted schema discovery version and its execution limits."""

    SCHEMA_V23 = "schema-discovery-v23"
    DISCOVERY_MAX_PROPOSALS = 128
    DISCOVERY_MAX_OUTPUT_BYTES = 512 * 1024
    DISCOVERY_TIMEOUT_SECONDS = 2400.0
    DISCOVERY_STAGE_TIMEOUT_SECONDS = 600.0
    DISCOVERY_STAGE_ATTEMPTS = 4

    COMPACT_ORIENTATION_STAGE = "schema-compact-orientation"
    COMPACT_DRAFT_STAGE = "schema-compact-draft"
    COMPACT_REPAIR_STAGE = "schema-compact-repair"
    COMPACT_STAGES = (
        COMPACT_ORIENTATION_STAGE,
        COMPACT_DRAFT_STAGE,
        COMPACT_REPAIR_STAGE,
    )
