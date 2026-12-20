"""Sanitized diagnostic for a portable field."""

from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.shared.diagnostics.issue import Issue


def invalid(code: str, field: str, message: str) -> InvalidBundleError:
    """Expose the failing contract and field without echoing supplied data."""
    return InvalidBundleError(issues=(Issue(code=code, path=(field,), message=message),))
