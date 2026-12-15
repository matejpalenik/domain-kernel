"""Verify the independently reviewed contract without rewriting the expectations."""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

from development.public_api.inspection import Source, Surface
from development.public_api.manifest import Contract, Planned

if TYPE_CHECKING:
    from pathlib import Path


def _check_planned_standards(contract: Contract) -> None:
    """Keep distinct acceptance obligations until each installed scenario qualifies."""
    for task, owner, consumer in (
        ("ontology_inspection", 96, "ontology.inspect"),
        ("owl", 120, "exchange.owl"),
        ("reasoning", 123, "ontology.reasoning"),
        ("pack_authoring", 124, "packs.authoring"),
        ("ontology_conversion", 125, "ontology.conversion"),
        ("pack_upgrade", 126, "packs.upgrade"),
    ):
        route = contract.planned.get(task) or contract.journeys.get(task)
        if route is None:
            msg = f"missing planned journey {task}"
            raise ValueError(msg)
        if isinstance(route, Planned) and route.owner != owner:
            msg = f"{task} expected owner {owner}, found {route.owner}"
            raise ValueError(msg)
        if route.consumer != consumer:
            msg = f"{task} expected consumer {consumer}, found {route.consumer}"
            raise ValueError(msg)


def _compare(*, name: str, expected: dict[str, str], actual: dict[str, str]) -> None:
    for key in sorted(expected.keys() | actual.keys()):
        if expected.get(key) != actual.get(key):
            label = f"{name}.{key}" if name else key
            msg = f"{label} expected {expected.get(key)!r}, found {actual.get(key)!r}"
            raise ValueError(msg)


def verify(*, root: Path) -> None:
    """Check all public exports, reachable declarations and existing evidence paths."""
    contract = Contract.load(root=root)
    _check_planned_standards(contract)
    source = Source(root=root)
    if len(set(source.names)) != len(source.names):
        raise ValueError("Duplicate root export")
    if missing := contract.names.keys() - set(source.names):
        msg = f"missing export {min(missing)}"
        raise ValueError(msg)
    entry = source.module(source.entry)
    declared = {
        name
        for name in entry.imports.keys() | entry.symbols.keys() | entry.variables.keys()
        if not name.startswith("_")
    }
    declared.update(
        name
        for name in entry.external
        if name not in {"TYPE_CHECKING", "import_module"} and not name.startswith("_")
    )
    if extra := (set(source.names) | declared) - contract.names.keys():
        msg = f"unclassified export {min(extra)}"
        raise ValueError(msg)
    surface = Surface(source=source, returned=set(contract.returned))
    surface.inspect(names=contract.checked)
    for name in sorted(surface.values.keys() | contract.values.keys()):
        if name not in contract.values:
            msg = f"{surface.owners[name]} exposes unclassified type {name}"
            raise ValueError(msg)
        if name not in surface.values:
            msg = f"missing reachable type {name}"
            raise ValueError(msg)
        _compare(name=name, expected=contract.values[name], actual=surface.values[name])
    _compare(name="", expected=contract.operations, actual=surface.operations)
    for route in contract.journeys.values():
        module, scenario = route.consumer.split(".")
        consumer = root / "development/public_api/consumers" / f"{module}.py"
        body = ast.parse(consumer.read_text()).body if consumer.is_file() else []
        operation = route.primary.removesuffix(".__init__").split(".")[-1]
        reachable = _reachable(body)
        if not any(
            isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
            and function.name == scenario
            and function.name in reachable
            and operation in _called_operations(function)
            for function in body
        ):
            msg = f"missing installed consumer {route.consumer} for {route.primary}"
            raise ValueError(msg)


def _called_operations(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    return {
        ast.unparse(node.func).split(".")[-1]
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
    }


def _reachable(body: list[ast.stmt]) -> set[str]:
    """Only count scenarios called by the executable entry point."""
    functions = {f.name: f for f in body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    pending = [
        node.func.id
        for guard in body
        if isinstance(guard, ast.If) and ast.unparse(guard.test) == "__name__ == '__main__'"
        for node in ast.walk(guard)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ]
    seen: set[str] = set()
    while pending:
        name = pending.pop()
        if name in functions and name not in seen:
            seen.add(name)
            pending.extend(_called_operations(functions[name]))
    return seen
