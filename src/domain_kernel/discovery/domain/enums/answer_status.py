"""State of one assigned competency question."""

from enum import StrEnum


class AnswerStatus(StrEnum):
    """State of one assigned competency question."""

    SUPPORTED = "supported"
    NO_ANSWER = "no_answer"
    CONFLICT = "conflict"
    UNFINISHED = "unfinished"
