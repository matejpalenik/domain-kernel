"""Strategy declaration only. Execution always needs a separate host decision."""

from enum import StrEnum


class ReinvocationSafety(StrEnum):
    """Strategy declaration only. Execution always needs a separate host decision."""

    SAFE = "safe"
    UNSAFE = "unsafe"
    UNKNOWN = "unknown"
