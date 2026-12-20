"""Single public entry point for immutable wire 2.0 releases."""

from domain_kernel.modeling.domain.bundle_validation import BundleValidation
from domain_kernel.modeling.domain.portable.bundle import (
    DomainModelBundle,
    require_valid_bundle,
    validate_bundle,
)

__all__ = ["BundleValidation", "DomainModelBundle", "require_valid_bundle", "validate_bundle"]
