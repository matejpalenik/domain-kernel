"""Atomic refusal of detached proposals."""

from typing import ClassVar

from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.errors.coded_domain_error import CodedDomainError


class ProposalValidationError(CodedDomainError):
    """The indexed issue prevents the entire batch from passing pre-admission checks."""

    _error_code: ClassVar[str] = "invalid_proposal_batch"
    issue: Issue

    def __init__(self, *, issue: Issue) -> None:
        """Expose a stable reason and path without echoing evidence or proposal text."""
        self.issue = issue
        super().__init__(message=f"{issue.code} at {issue.path}: {issue.message}")
