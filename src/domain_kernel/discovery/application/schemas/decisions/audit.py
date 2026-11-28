"""Discovery audit."""

from __future__ import annotations

from pydantic import BaseModel, Field

from domain_kernel.discovery.application.schemas.decisions.call_receipt import CallReceipt
from domain_kernel.discovery.application.schemas.decisions.route import Route
from domain_kernel.discovery.application.settings.endpoint_decision_settings import (
    MODEL,
    TEMPLATE,
    THRESHOLD,
    VERSION,
)


class Audit(BaseModel):
    """Gate policy and individual routes pinned with the checked graph."""

    version: str = VERSION
    template: str = TEMPLATE
    threshold: float = THRESHOLD
    model: str = MODEL
    routes: list[Route]
    calls: list[CallReceipt] = Field(default_factory=list)
