"""Identify a refusal without disclosing source data or private storage coordinates."""

from enum import StrEnum


class EvidenceReadReason(StrEnum):
    """Identify a refusal without disclosing source data or private storage coordinates."""

    INVALID_BYTE_LIMIT = "invalid_byte_limit"
    PAGE_LIMIT_EXCEEDED = "page_limit_exceeded"
    CAPTURE_NOT_AUTHORIZED = "capture_not_authorized"
    INVALID_CURSOR = "invalid_cursor"
    CURSOR_SCOPE_MISMATCH = "cursor_scope_mismatch"
    BYTE_ALLOWANCE_EXHAUSTED = "byte_allowance_exhausted"
    PAGE_READ_LIMIT = "page_read_limit"
    CAPTURE_LIMIT = "capture_limit"
    WITNESS_LIMIT = "witness_limit"
    CONCURRENT_READ_LIMIT = "concurrent_read_limit"
    ENTRY_TOO_LARGE = "entry_too_large"
    EVIDENCE_UNAVAILABLE = "evidence_unavailable"
    CAPTURE_MISMATCH = "capture_mismatch"
    EXACT_CONTENT_UNVERIFIABLE = "exact_content_unverifiable"
    INVOCATION_REVOKED = "invocation_revoked"
    DEADLINE_EXCEEDED = "deadline_exceeded"
    LEASE_LOST = "lease_lost"
    UNKNOWN_WITNESS = "unknown_witness"
    INVALID_RANGE = "invalid_range"
    CORRESPONDENCE_UNAVAILABLE = "correspondence_unavailable"
    CORRESPONDENCE_MISMATCH = "correspondence_mismatch"
    MATERIALIZATION_LIMIT = "materialization_limit"
