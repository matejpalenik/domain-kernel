"""Bound declared constraint languages without interpreting their business semantics."""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.proposal_schema_policy import ProposalSchemaPolicy
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.modeling.application.errors.missing_dependency_error import (
    MissingDependencyError,
)
from domain_kernel.modeling.application.shacl_shapes import SHACL_CORE_PREDICATES
from domain_kernel.modeling.domain.rdf_graphs import RDF, SH
from domain_kernel.ontologies import load_ontology
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.enums.constraint_language import ConstraintLanguage
from domain_kernel.shared.domain.enums.ontology_syntax import OntologySyntax
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.business_decision_definition import (
    BusinessDecisionDefinition,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.ontology_document import OntologyDocument
from domain_kernel.shared.domain.value_objects.ontology_document_pin import OntologyDocumentPin
from domain_kernel.shared.domain.value_objects.ontology_limits import OntologyLimits
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.errors.unsupported_capability_error import UnsupportedCapabilityError
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Iterator

    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.value_objects.constraint_definition import ConstraintDefinition

type _Path = tuple[str | int, ...]
_MAX_EXPRESSION = 65536
_MAX_SHAPES = 8
_CODE = re.compile(r"(?m)^\s*(?:`{3}|#!)|__\w+__|:=|\x00")
_ALLOWED = SHACL_CORE_PREDICATES | {f"{RDF}first", f"{RDF}rest", f"{RDF}type"}


class ProposalConstraintPolicy:
    """Identify pending obligations and validate only their bounded, declarative profile."""

    @classmethod
    def obligations(cls, *, batch: ProposalBatch) -> tuple[Issue, ...]:
        """Retain obligations separately from a successful structural check."""
        pending: list[Issue] = []
        shapes = 0
        for index, proposal in enumerate(batch.proposals):
            path = ("proposals", index, "content", "body")
            for suffix, language, text in cls._expressions(body=proposal.content.body):
                location = (*path, *suffix)
                shapes += int(language is ConstraintLanguage.SHACL)
                try:
                    cls._expression(language=language, text=text, shapes=shapes)
                except (MissingDependencyError, UnsupportedCapabilityError):
                    raise ProposalValidationError(
                        issue=Issue(
                            code="unsupported_constraint_profile",
                            path=location,
                            message="Enable the local ontology parser to verify the SHACL profile.",
                        )
                    ) from None
                except (ValueError, TypeError, ArithmeticError, DomainKernelError, RecursionError):
                    raise ProposalValidationError(
                        issue=Issue(
                            code="unsafe_constraint",
                            path=location,
                            message="Supply bounded, inert text, local JSON Schema or SHACL Core.",
                        )
                    ) from None
                pending.append(
                    Issue(
                        code="unqualified_obligation",
                        path=location,
                        message="Review or validate this obligation independently.",
                    )
                )
        return tuple(pending)

    @classmethod
    def _expression(cls, *, language: ConstraintLanguage, text: str, shapes: int) -> None:
        """Bound each expression and the number of parser calls per batch."""
        if shapes > _MAX_SHAPES or len(text.encode()) > _MAX_EXPRESSION:
            raise ValueError
        if language is ConstraintLanguage.JSON_SCHEMA:
            ProposalSchemaPolicy.check(text=text)
        elif language is ConstraintLanguage.SHACL:
            cls._shacl(payload=text.encode())
        else:
            cls._text(text=text)

    @staticmethod
    def _text(*, text: str) -> None:
        """Distinguish plain prose and comparisons from Python statements without execution."""
        if _CODE.search(text):
            raise ValueError
        try:
            syntax = ast.parse(text.strip(), mode="exec")
        except SyntaxError:
            return
        if any(not isinstance(node, ast.Expr) for node in syntax.body):
            raise ValueError
        if any(
            isinstance(
                node,
                (
                    ast.Call,
                    ast.Lambda,
                    ast.Await,
                    ast.Yield,
                    ast.YieldFrom,
                    ast.comprehension,
                    ast.FormattedValue,
                ),
            )
            for node in ast.walk(syntax)
        ):
            raise ValueError

    @staticmethod
    def _expressions(*, body: DefinitionBody) -> Iterator[tuple[_Path, ConstraintLanguage, str]]:
        """Visit the closed set of authored expressions and acceptance obligations."""
        if isinstance(body, RuleDefinition):
            yield from ProposalConstraintPolicy._constraints(items=tuple(body.constraints), path=())
            yield ("statement",), ConstraintLanguage.TEXT, body.statement
        elif isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
            for index, attribute in enumerate(body.attributes):
                yield from ProposalConstraintPolicy._constraints(
                    items=tuple(attribute.constraints), path=("attributes", index)
                )
        elif isinstance(body, (BusinessDecisionDefinition, ProcessDefinition)):
            for index, condition in enumerate(body.conditions):
                yield (
                    ("conditions", index, "expression"),
                    ConstraintLanguage.TEXT,
                    condition.expression,
                )
        elif isinstance(body, AcceptanceCheckDefinition):
            yield ("statement",), ConstraintLanguage.TEXT, body.statement.value

    @staticmethod
    def _constraints(
        *, items: tuple[ConstraintDefinition, ...], path: _Path
    ) -> Iterator[tuple[_Path, ConstraintLanguage, str]]:
        """Keep exact owner and ordered field positions in diagnostics."""
        for index, entry in enumerate(items):
            yield (*path, "constraints", index), entry.language, entry.expression

    @staticmethod
    def _shacl(*, payload: bytes) -> None:
        """Parse one in-memory Turtle document. Never supply a resolver or run a shape."""
        pin = OntologyDocumentPin(
            document_iri=Iri(value="https://example.invalid/proposal/"),
            content_hash=Hashing.hash_bytes(content=payload),
        )
        closure = load_ontology(
            document=OntologyDocument(pin=pin, syntax=OntologySyntax.TURTLE, payload=payload),
            limits=OntologyLimits(
                max_bytes=_MAX_EXPRESSION, max_documents=1, max_statements=1024, timeout_ms=2500
            ),
        )
        rows = closure.documents[0].statements
        if not rows or closure.imports or closure.contexts:
            raise ValueError
        for row in rows:
            if row.predicate.value not in _ALLOWED:
                raise ValueError
            if row.predicate.value == f"{RDF}type" and row.object not in (
                Iri(value=f"{SH}NodeShape"),
                Iri(value=f"{SH}PropertyShape"),
            ):
                raise ValueError
