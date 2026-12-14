"""Script the CFPB tutorial's discovery responses over actual issued evidence."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from domain_kernel import ModelGateway, ModelResponse

if TYPE_CHECKING:
    from domain_kernel import ModelRequest


@dataclass(kw_only=True)
class MortgageReplayGateway(ModelGateway):
    """Replay sample discovery decisions while resolving citations against each request."""

    calls: int = 0

    @property
    def supports_schema_discovery(self) -> bool:
        """Support the structured stages exercised by the mortgage lesson."""
        return True

    @override
    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        """Return a scripted draft or question check for the supplied documents."""
        self.calls += 1
        closing = '"closing-forms"' in (request.context_json or "")
        question = "closing-forms" if closing else "estimate-forms"
        if request.provider_stage == "schema-compact-draft":
            payload = (
                MortgageReplayGateway._closing(request=request, question=question)
                if closing
                else MortgageReplayGateway._estimate(request=request, question=question)
            )
        elif request.provider_stage == "schema-compact-repair":
            name, fragment = (
                ("closing-disclosure", "statement of final loan terms and closing costs")
                if closing
                else ("loan-estimate", "completed Loan Estimate")
            )
            payload = {
                "drop": [],
                "upsert": {"concepts": [], "relationships": [], "questions": []},
                "label_edits": [],
                "label_flags": [],
                "checks": [
                    {
                        "facet_id": 1,
                        "example": None,
                        "contrast": None,
                        "status": "supported",
                        "concepts": [name],
                        "links": [],
                        "witnesses": [
                            MortgageReplayGateway._span(request=request, fragment=fragment)
                        ],
                        "reason": "The supplied sample describes the disclosure.",
                    }
                ],
            }
        else:
            msg = f"Unexpected mortgage replay stage {request.provider_stage!r}"
            raise ValueError(msg)

        return ModelResponse(output_json=json.dumps(payload), model_id="replay/cfpb-mortgage")

    @staticmethod
    def _span(*, request: ModelRequest, fragment: str) -> str:
        """Select an SDK-issued span containing the cited wording."""
        for part in request.inputs:
            for match in re.finditer(
                r"\[(E\d+\.\d+)\]\s*(.*?)(?=\[E\d+\.\d+\]|\Z)", part.text, flags=re.DOTALL
            ):
                text = " ".join(match[2].split())
                if fragment.casefold() in text.casefold():
                    return match[1]

        msg = f"The issued evidence did not contain {fragment!r}."
        raise ValueError(msg)

    @staticmethod
    def _row(
        *, name: str, display_name: str, meaning: str, question: str, witness: str
    ) -> dict[str, object]:
        """Represent one proposal with an exact issued witness."""
        return {
            "name": name,
            "display_name": display_name,
            "meaning": meaning,
            "witnesses": [witness],
            "question_ids": [question],
            "applicability": "The sample fixed-rate purchase.",
            "modality": "descriptive",
            "qualifiers": [],
        }

    @staticmethod
    def _estimate(*, request: ModelRequest, question: str) -> dict[str, object]:
        """Propose the estimate model with one deliberate conflation for human review."""
        cover = MortgageReplayGateway._span(request=request, fragment="completed Loan Estimate")
        cash = MortgageReplayGateway._span(request=request, fragment="Estimated Cash to Close")
        costs = MortgageReplayGateway._span(request=request, fragment="Estimated Closing Costs")
        terms = (
            (
                "mortgage-loan",
                "Mortgage loan",
                "A loan used to finance a property purchase.",
                cover,
            ),
            ("loan-estimate", "Loan Estimate", "A disclosure of estimated terms and costs.", cover),
            (
                "closing-costs",
                "Closing costs",
                "Costs charged for completing the transaction.",
                costs,
            ),
            ("cash-to-close", "Cash to close", "Another name for closing costs.", cash),
        )
        return {
            "concepts": [
                MortgageReplayGateway._row(
                    name=name, display_name=label, meaning=meaning, question=question, witness=span
                )
                for name, label, meaning, span in terms
            ],
            "relationships": [
                {
                    **MortgageReplayGateway._row(
                        name="estimate-describes-loan",
                        display_name="Estimate describes loan",
                        meaning="A Loan Estimate describes estimated terms for a mortgage loan.",
                        question=question,
                        witness=cover,
                    ),
                    "source": "loan-estimate",
                    "target": "mortgage-loan",
                    "record_binding": None,
                }
            ],
            "questions": [],
            "unresolved_facets": [],
        }

    @staticmethod
    def _closing(*, request: ModelRequest, question: str) -> dict[str, object]:
        """Extend the model with a second disclosure of the same loan."""
        final = MortgageReplayGateway._span(
            request=request, fragment="statement of final loan terms and closing costs"
        )
        comparison = MortgageReplayGateway._span(
            request=request, fragment="document with your Loan Estimate"
        )
        return {
            "concepts": [
                MortgageReplayGateway._row(
                    name="closing-disclosure",
                    display_name="Closing Disclosure",
                    meaning="A disclosure of final mortgage terms and costs at closing.",
                    question=question,
                    witness=final,
                )
            ],
            "relationships": [
                {
                    **MortgageReplayGateway._row(
                        name="disclosure-describes-loan",
                        display_name="Disclosure describes loan",
                        meaning="A Closing Disclosure describes final mortgage terms.",
                        question=question,
                        witness=final,
                    ),
                    "source": "closing-disclosure",
                    "target": "mortgage-loan",
                    "record_binding": None,
                },
                {
                    **MortgageReplayGateway._row(
                        name="disclosure-compared-with-estimate",
                        display_name="Disclosure is compared with estimate",
                        meaning="The Closing Disclosure and Loan Estimate can be compared.",
                        question=question,
                        witness=comparison,
                    ),
                    "source": "closing-disclosure",
                    "target": "loan-estimate",
                    "record_binding": None,
                },
            ],
            "questions": [],
            "unresolved_facets": [],
        }
