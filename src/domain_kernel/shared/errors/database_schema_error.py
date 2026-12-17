"""Stable internal exception for database adapters."""

from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError


class DatabaseSchemaError(DomainKernelError):
    """Database setup could not find or establish a compatible schema."""

    def __init__(
        self, *, message: str, code: str = "database_schema", retryable: bool = False
    ) -> None:
        """Preserve the adapter error code unless a more precise finding is available."""
        super().__init__(message=message, code=code, retryable=retryable)
