"""Shared #86, #107, #99 and #100 expectations, independent of production traversal."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import domain_kernel as dk
from domain_kernel.shared.hashing import Hashing
from tests.support.discovery.pipeline.fixtures import SCOPE, batch, local, propose

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope


@dataclass(frozen=True, kw_only=True)
class Vector:
    """One typed positive, adverse replacement and later stage oracle."""

    key: str
    valid: dk.DefinitionBody
    invalid: dk.DefinitionBody
    edges: tuple[str, ...]
    positions: tuple[str, ...]
    refusal: str
    members: tuple[str, ...]
    reviewed: str
    stale: str
    portable: str
    witness: str = "policy"
    loss: str = "Remove policy from the citation inventory. Refuse the entire batch."
    change: str = (
        "Replace Domestic only with Export only. Refuse original seal and require fresh review."
    )
    owners: tuple[int, ...] = (86, 107, 99, 100)


def closure(label: str = "kilo") -> dk.OntologyClosure:
    """One asserted named individual from a pinned, self-contained N-Triples document."""
    subject = dk.Iri(value=f"https://example.org/{label}")
    predicate = dk.Iri(value="http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
    kind = dk.Iri(value="http://www.w3.org/2002/07/owl#NamedIndividual")
    raw = f"<{subject.value}> <{predicate.value}> <{kind.value}> .".encode()
    pin = dk.OntologyDocumentPin(
        document_iri=dk.Iri(value="https://example.org/units.ttl"),
        content_hash=Hashing.hash_bytes(content=raw),
    )
    parsed = dk.ParsedOntology(
        document=dk.OntologyDocument(pin=pin, syntax=dk.OntologySyntax.TURTLE, payload=raw),
        parser_id="fixture",
        parser_version="1",
        statements=(dk.OntologyStatement(subject=subject, predicate=predicate, object=kind),),
        terms=(
            dk.OntologyTermReference(
                source=pin, term_iri=subject, entity_kind=dk.OntologyEntityKind.INDIVIDUAL
            ),
        ),
    )
    return dk.OntologyClosure(
        root=pin,
        documents=(parsed,),
        imports=(),
        contexts=(),
        resources=(),
        content_hash=dk.OntologyClosure.compute_hash(
            root=pin, documents=(parsed,), imports=(), contexts=(), resources=()
        ),
    )


def process() -> dk.ProcessDefinition:
    """An exclusive feedback loop with a reachable normal exit."""
    buyer = dk.Role(name="buyer", meaning="Checks the order.")
    start = dk.Event(name="received", kind=dk.EventKind.START)
    check = dk.Activity(
        name="check",
        roles=(buyer,),
        inputs=(local("order"),),
        outputs=(local("mass"),),
        decision=local("route"),
    )
    end = dk.Event(name="done", kind=dk.EventKind.END)
    gate = dk.Gateway(
        name="review", direction=dk.GatewayDirection.SPLIT, kind=dk.GatewayKind.EXCLUSIVE
    )
    guard = dk.Condition(
        name="missing", expression="Supplier missing", description="The supplier is missing."
    )
    return dk.ProcessDefinition(
        roles=(buyer,),
        activities=(check,),
        events=(start, end),
        gateways=(gate,),
        conditions=(guard,),
        flows=(
            dk.Flow(name="start", source=start, target=check),
            dk.Flow(name="test", source=check, target=gate),
            dk.Flow(
                name="retry",
                source=gate,
                target=check,
                kind=dk.FlowKind.CONDITIONAL,
                condition=guard,
            ),
            dk.Flow(name="finish", source=gate, target=end, kind=dk.FlowKind.DEFAULT),
        ),
    )


def decision() -> dk.BusinessDecisionDefinition:
    """Two rows where order changes meaning and both values are typed."""
    exceeds = dk.Condition(
        name="large", description="Threshold.", expression="count > 5", input_ids=("count",)
    )
    return dk.BusinessDecisionDefinition(
        inputs=(
            dk.DecisionInput(
                id="count",
                name="Count",
                definition_id=local("order"),
                data_type=dk.DataType.INTEGER,
            ),
        ),
        outputs=(
            dk.DecisionOutput(
                id="manual",
                name="Manual",
                definition_id=local("order"),
                data_type=dk.DataType.BOOLEAN,
            ),
        ),
        conditions=(exceeds,),
        hit_policy=dk.HitPolicy.FIRST,
        rules=(
            dk.DecisionRule(
                id="large",
                condition_ids=(exceeds.id,),
                output_values=(("manual", dk.DecisionValue(value=True)),),
            ),
            dk.DecisionRule(
                id="default",
                condition_ids=(),
                output_values=(("manual", dk.DecisionValue(value=False)),),
            ),
        ),
    )


def restriction(expression: str = "At least one digit.") -> dk.ConstraintDefinition:
    """A keyed criterion with no executable semantics."""
    return dk.ConstraintDefinition(
        id="digits",
        description="Order number.",
        expression=expression,
        language=dk.ConstraintLanguage.TEXT,
    )


def inventory() -> tuple[ProposalScope, tuple[Vector, ...]]:
    """Construct the eleven rows before the SDK checks any references."""
    graph = closure()
    term = graph.documents[0].terms[0]
    foreign = closure("mile").documents[0].terms[0]
    typed = dk.RelationTypeRef(vocabulary="procurement", version="1", code="supplier")
    scope = replace(
        SCOPE, context=dk.DiscoveryContext(ontologies=(graph,), relation_types=(typed,))
    )
    missing = local("absent")
    number = dk.AttributeDefinition.string(
        name="number",
        required=True,
        constraints=(restriction(),),
        terminology=dk.Terminology(
            labels=(
                dk.LocalizedLabel(
                    text=dk.LabelText(value="Number"), language=dk.LanguageTag(value="en")
                ),
            )
        ),
    )
    parent = dk.AttributeDefinition.reference(name="parent", target=local("order"))
    quantity = dk.AttributeDefinition(
        name="quantities",
        value_type=dk.StructuredValueType(structure=local("mass")),
        collection=dk.CollectionKind.LIST,
        min_items=dk.Count(value=1),
        max_items=dk.Count(value=4),
    )
    concept = dk.ConceptDefinition(
        attributes=(number, parent, quantity),
        keys=(dk.KeyDefinition(name="identity", attributes=(number.id,)),),
    )
    amount = dk.AttributeDefinition.decimal(name="amount", required=True)
    unit = dk.AttributeDefinition.value_set(name="unit", value_set=local("units"), required=True)
    mass = dk.StructuredValueDefinition(
        attributes=(amount, unit),
        quantity=dk.QuantityBinding(magnitude=amount.id, unit=unit.id, quantity_kind=term),
    )
    member = dk.ValueSetMember(
        code=dk.BusinessCode(value="kg"),
        label=dk.LabelText(value="kg"),
        meaning=dk.MeaningText(value="Kilogram."),
        unit=local("kilo"),
    )
    vocabulary = dk.ValueSetDefinition(members=(member,), membership=dk.ValueSetMembership.CLOSED)
    relationship = dk.RelationshipDefinition(
        source_concept_id=local("order"),
        target_concept_id=local("order"),
        relation_type=typed,
        cardinality=dk.RelationshipCardinality.many_to_one(),
    )
    rule = dk.CardinalityRule(
        focus=local("order"),
        relationship=local("related"),
        minimum=dk.Count(value=1),
        when=dk.AttributeEquals(attribute=number.id, value="42"),
    )
    obligation = dk.RuleDefinition(
        statement="Require a parent for order 42 unless cancelled.",
        cardinality=rule,
        constraints=(restriction(),),
    )
    criterion = dk.AcceptanceCheckDefinition(
        statement=dk.MeaningText(value="Orders include quantities."),
        requirement=dk.CheckRequirement.REQUIRED,
        predicate=dk.QuantityRequiredCheck(structure=local("mass")),
    )
    route = decision()
    flow = process()
    bad_task = dk.Activity.restore(
        id=flow.activities[0].id,
        role_ids=flow.activities[0].role_ids,
        name="check",
        display_name="check",
        input_ids=(missing,),
        output_ids=(),
        decision_id=local("route"),
        evidence=(),
    )
    bad_flows = tuple(
        dk.Flow.restore(
            id=f.id,
            name=f.name,
            display_name=f.display_name,
            kind=f.kind,
            source_id=f.source_id,
            target_id=f.target_id,
            condition_id=f.condition_id,
            evidence=(),
        )
        for f in flow.flows
    )
    path = dk.ModelTermReference(
        definition=local("order"),
        entity_kind=dk.OntologyEntityKind.DATA_PROPERTY,
        local_path=("attributes", number.id.value),
    )
    link = dk.SemanticLinkDefinition(
        subject=path, object=term, relation=dk.SemanticRelation.SEE_ALSO
    )
    return scope, (
        Vector(
            key="order",
            refusal="unresolved_shape_reference",
            positions=(
                "attributes[].id",
                "attributes[].constraints[].id",
                "attributes[].value_type.concept",
                "attributes[].value_type.structure",
                "attributes[].value_type.value_set",
                "keys[].id",
                "keys[].attributes[]",
            ),
            valid=concept,
            invalid=replace(
                concept,
                attributes=(
                    number,
                    parent.with_value_type(value_type=dk.ConceptReferenceType(concept=missing)),
                    quantity,
                ),
            ),
            edges=("attributes.1.value_type.concept", "attributes.2.value_type.structure"),
            members=("attribute", "attribute", "attribute", "constraint", "key"),
            reviewed="Bind key to number and constraint to that attribute. Retain the self edge.",
            stale="Refuse moved number, key or constraint.",
            portable="Required number, English label, owned key and ordered quantities 1..4.",
        ),
        Vector(
            key="mass",
            refusal="cyclic_structured_embedding",
            positions=(
                "attributes[].id",
                "attributes[].constraints[].id",
                "attributes[].value_type.concept",
                "attributes[].value_type.structure",
                "attributes[].value_type.value_set",
                "quantity.magnitude",
                "quantity.unit",
                "quantity.quantity_kind.source",
            ),
            valid=mass,
            invalid=replace(
                mass,
                attributes=(
                    amount,
                    unit,
                    dk.AttributeDefinition(
                        name="recursive", value_type=dk.StructuredValueType(structure=local("mass"))
                    ),
                ),
            ),
            edges=("attributes.1.value_type.value_set",),
            members=("attribute", "attribute"),
            reviewed="Bind owned magnitude, unit and the approved quantity kind.",
            stale="Refuse moved unit or quantity pin.",
            portable="Decimal magnitude, closed unit field and exact quantity kind.",
        ),
        Vector(
            key="kilo",
            refusal="ontology_term_missing",
            positions=("ontology_term.source",),
            valid=dk.UnitDefinition(symbol="kg", ontology_term=term),
            invalid=dk.UnitDefinition(symbol="kg", ontology_term=foreign),
            edges=(),
            members=(),
            reviewed="Keep the selected individual term.",
            stale="Refuse changed document pin.",
            portable="kg with exact term IRI, kind and pin.",
        ),
        Vector(
            key="units",
            refusal="unresolved_shape_reference",
            positions=("members[].code", "members[].unit", "members[].ontology_term.source"),
            valid=vocabulary,
            invalid=replace(vocabulary, members=(replace(member, unit=missing),)),
            edges=("members.0.unit",),
            members=("member",),
            reviewed="Bind code kg to the reviewed unit.",
            stale="Refuse reassigned code or unit.",
            portable="CLOSED, ordered kg code and mapped unit.",
        ),
        Vector(
            key="related",
            refusal="shape_reference_kind",
            positions=(
                "source_concept_id",
                "target_concept_id",
                "relation_type",
                "cardinality.outgoing.minimum",
                "cardinality.outgoing.maximum",
                "cardinality.incoming.minimum",
                "cardinality.incoming.maximum",
            ),
            valid=relationship,
            invalid=replace(relationship, target_concept_id=local("mass")),
            edges=("source_concept_id", "target_concept_id"),
            members=("incoming", "incoming", "outgoing", "outgoing"),
            reviewed="Bind both endpoints, predicate and directional bounds.",
            stale="Refuse predicate version or endpoint change.",
            portable="Ordered endpoints, exact vocabulary and outgoing 0..1, incoming 0..*.",
        ),
        Vector(
            key="parent",
            refusal="invalid_rule_binding",
            positions=(
                "constraints[].id",
                "cardinality.focus",
                "cardinality.relationship",
                "cardinality.applicable_class",
                "cardinality.when.attribute",
            ),
            valid=obligation,
            invalid=replace(
                obligation,
                cardinality=replace(rule, when=dk.AttributeEquals(attribute=unit.id, value="42")),
            ),
            edges=("cardinality.focus", "cardinality.relationship"),
            members=("constraint",),
            reviewed="Bind when.attribute under focus and keep the cancellation exception.",
            stale="Refuse a moved number or constraint.",
            portable="Inert text, minimum one and trigger 42.",
        ),
        Vector(
            key="inspect",
            refusal="shape_reference_kind",
            positions=("predicate.structure", "predicate.left", "predicate.right"),
            valid=criterion,
            invalid=replace(
                criterion, predicate=dk.QuantityRequiredCheck(structure=local("order"))
            ),
            edges=("predicate.structure",),
            members=(),
            reviewed="Map the quantity check to mass without a pass result.",
            stale="Refuse a changed structure.",
            portable="Required quantity criterion without evaluation.",
        ),
        Vector(
            key="workflow",
            refusal="unresolved_shape_reference",
            positions=(
                "roles[].id",
                "events[].id",
                "gateways[].id",
                "activities[].id",
                "activities[].role_ids[]",
                "activities[].input_ids[]",
                "activities[].output_ids[]",
                "activities[].decision_id",
                "conditions[].id",
                "conditions[].input_ids[]",
                "flows[].id",
                "flows[].source_id",
                "flows[].target_id",
                "flows[].condition_id",
            ),
            valid=flow,
            invalid=replace(flow, activities=(bad_task,), flows=bad_flows),
            edges=(
                "activities.0.input_ids.0",
                "activities.0.output_ids.0",
                "activities.0.decision_id",
            ),
            members=(
                "activity",
                "event",
                "event",
                "role",
                "gateway",
                "condition",
                "flow",
                "flow",
                "flow",
                "flow",
            ),
            reviewed="Bind assigned role, typed flow endpoints, guard, decision and ordered I/O.",
            stale="Refuse moved guard or node.",
            portable="Preserve the conditional cycle and default exit.",
        ),
        Vector(
            key="route",
            refusal="unresolved_shape_reference",
            positions=(
                "inputs[].id",
                "inputs[].definition_id",
                "outputs[].id",
                "outputs[].definition_id",
                "conditions[].id",
                "conditions[].input_ids[]",
                "rules[].id",
                "rules[].condition_ids[]",
                "rules[].output_values[].key",
            ),
            valid=route,
            invalid=replace(route, inputs=(replace(route.inputs[0], definition_id=missing),)),
            edges=("inputs.0.definition_id", "outputs.0.definition_id"),
            members=("input", "output", "condition", "rule", "rule"),
            reviewed="Bind input_ids, condition_ids and output_values by owner.",
            stale="Refuse changed count binding or rule order.",
            portable="FIRST, large before default, true then false.",
        ),
        Vector(
            key="mapping",
            refusal="semantic_endpoint_kind",
            positions=(
                "subject.definition",
                "subject.local_path",
                "subject.source",
                "object.definition",
                "object.local_path",
                "object.source",
            ),
            valid=link,
            invalid=replace(
                link, subject=replace(path, local_path=("attributes", amount.id.value))
            ),
            edges=("subject.definition",),
            members=(),
            reviewed="Bind number path to the model property and object to the exact term.",
            stale="Refuse a different field owner or term kind.",
            portable="Directed SEE_ALSO from data property to individual.",
        ),
        Vector(
            key="module",
            refusal="unapproved_closure",
            positions=(
                "ontology.root",
                "ontology.documents[].document.pin",
                "ontology.imports[]",
                "ontology.contexts[]",
                "ontology.resources[].pin",
                "ontology.content_hash",
            ),
            valid=dk.OntologyModuleDefinition(ontology=graph),
            invalid=dk.OntologyModuleDefinition(ontology=closure("mile")),
            edges=(),
            members=(),
            reviewed="Keep host root, documents, imports, contexts, resources and hash.",
            stale="Refuse substituted closure or incomplete bindings.",
            portable="One exact document with the asserted individual.",
        ),
    )


def connected(rows: tuple[Vector, ...], *, adverse: str | None = None) -> dk.ProposalBatch:
    """Replace only the named row and retain every unrelated proposal."""
    return batch(*(propose(r.key, r.invalid if r.key == adverse else r.valid) for r in rows))
