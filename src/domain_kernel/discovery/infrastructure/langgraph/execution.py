"""Compose the stages for one scoped LangGraph execution."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
from domain_kernel.discovery.infrastructure.langgraph.extraction_stages import ExtractionStages
from domain_kernel.discovery.infrastructure.langgraph.focused_omission_stage import (
    FocusedOmissionStage,
)
from domain_kernel.discovery.infrastructure.langgraph.held_endpoint_stage import HeldEndpointStage
from domain_kernel.discovery.infrastructure.langgraph.relationship_stages import RelationshipStages
from domain_kernel.discovery.infrastructure.langgraph.response_assembly import ResponseAssembly
from domain_kernel.discovery.infrastructure.langgraph.stage_checkpoint import StageCheckpoint
from domain_kernel.discovery.infrastructure.langgraph.stage_evidence import StageEvidence
from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
from domain_kernel.discovery.infrastructure.langgraph.verification_stages import VerificationStages

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.infrastructure.langgraph.lang_graph_configuration import (
        LangGraphConfiguration,
    )

__all__ = ["_Execution"]


@final
class _Execution:
    """Bind each stage to one request state and the collaborators it calls."""

    def __init__(self, *, config: LangGraphConfiguration, request: ModelRequest) -> None:
        """Create the stage components and their shared state for one request."""
        self.state = ExecutionState(config=config, request=request)
        self.assembly = ResponseAssembly(state=self.state)
        self.checkpoint = StageCheckpoint(state=self.state)
        self.evidence = StageEvidence(state=self.state)
        self.inference = StageInference(state=self.state)
        self.omissions = FocusedOmissionStage(
            state=self.state,
            assembly=self.assembly,
            evidence=self.evidence,
            inference=self.inference,
        )
        self.verification = VerificationStages(
            state=self.state, evidence=self.evidence, inference=self.inference
        )
        self.extraction = ExtractionStages(
            state=self.state,
            evidence=self.evidence,
            inference=self.inference,
            verification=self.verification,
        )
        self.held = HeldEndpointStage(
            state=self.state,
            assembly=self.assembly,
            inference=self.inference,
            verification=self.verification,
        )
        self.relationships = RelationshipStages(
            state=self.state,
            assembly=self.assembly,
            evidence=self.evidence,
            inference=self.inference,
            verification=self.verification,
        )
