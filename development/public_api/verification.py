"""Verify the independently reviewed contract without rewriting the expectations."""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING, Final

from development.public_api.inspection import Source, Surface
from development.public_api.manifest import Contract

if TYPE_CHECKING:
    from pathlib import Path

    from development.public_api.inspection import Function
    from development.public_api.manifest import Journey


class ContractVerifier:
    """Compare a reviewed boundary with the declarations and consumer programs on disk."""

    def __init__(self, *, root: Path) -> None:
        """Read both sources and consumer examples from the supplied repository."""
        self._root: Final = root

    def check(self, contract: Contract) -> None:
        """Check source identity, API declarations and installation profiles."""
        self._check_surface(contract)
        for route in contract.journeys.values():
            self._check_consumer(route)
        profiles = {"core", *contract.runners.values()}
        if unknown := profiles - {"core", *contract.extras}:
            msg = f"Unknown installation profile {min(unknown)}"
            raise ValueError(msg)
        used = {name for profile in profiles for name in contract.consumers_for(profile=profile)}
        if unused := contract.runners.keys() - used:
            msg = f"Unused installed consumer script {min(unused)}"
            raise ValueError(msg)
        directory = self._root / "development/public_api/consumers"
        if skipped := {file.stem for file in directory.glob("*.py")} - used:
            msg = f"Unregistered consumer script {min(skipped)}"
            raise ValueError(msg)

    def _check_surface(self, contract: Contract) -> None:
        source = Source(root=self._root)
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
            self._compare(name=name, expected=contract.values[name], actual=surface.values[name])
        self._compare(name="", expected=contract.operations, actual=surface.operations)
        self._compare(
            name="implementation",
            expected=contract.implementations,
            actual=surface.implementations,
        )

    @staticmethod
    def _compare(*, name: str, expected: dict[str, str], actual: dict[str, str]) -> None:
        for key in sorted(expected.keys() | actual.keys()):
            if expected.get(key) != actual.get(key):
                label = f"{name}.{key}" if name else key
                msg = f"{label} expected {expected.get(key)!r}, found {actual.get(key)!r}"
                raise ValueError(msg)

    def _check_consumer(self, route: Journey) -> None:
        module, scenario = route.consumer.split(".")
        consumer = self._root / "development/public_api/consumers" / f"{module}.py"
        body = ast.parse(consumer.read_text()).body if consumer.is_file() else []
        operation = route.primary.removesuffix(".__init__")
        reachable = self._reachable(body)
        if not any(
            isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
            and function.name == scenario
            and function.name in reachable
            and operation in self._called_operations(body=body, function=function)
            for function in body
        ):
            msg = f"missing installed consumer {route.consumer} for {route.primary}"
            raise ValueError(msg)

    @staticmethod
    def _sdk_imports(body: list[ast.stmt]) -> dict[str, str]:
        bindings: dict[str, str] = {}
        for item in body:
            if isinstance(item, ast.Import):
                for alias in item.names:
                    if alias.name == "domain_kernel":
                        bindings[alias.asname or alias.name] = ""
            elif isinstance(item, ast.ImportFrom) and item.module == "domain_kernel":
                bindings.update((alias.asname or alias.name, alias.name) for alias in item.names)
        return bindings

    @classmethod
    def _called_operations(cls, *, body: list[ast.stmt], function: Function) -> set[str]:
        """Resolve public imports, typed receivers and locally constructed SDK values."""
        bindings = cls._sdk_imports(body)
        args = function.args
        for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
            if arg.annotation and (owner := cls._sdk_name(arg.annotation, bindings)):
                bindings[arg.arg] = owner
        for item in function.body:
            if (
                isinstance(item, ast.AnnAssign)
                and isinstance(item.target, ast.Name)
                and (owner := cls._sdk_name(item.annotation, bindings))
            ):
                bindings[item.target.id] = owner
            if (
                isinstance(item, ast.Assign)
                and isinstance(item.value, ast.Call)
                and (owner := cls._sdk_name(item.value.func, bindings))
            ):
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        bindings[target.id] = owner
        return {
            operation
            for node in ast.walk(function)
            if isinstance(node, ast.Call) and (operation := cls._sdk_name(node.func, bindings))
        }

    @classmethod
    def _sdk_name(cls, expression: ast.expr, bindings: dict[str, str]) -> str | None:
        if isinstance(expression, ast.Name):
            return bindings.get(expression.id)
        if isinstance(expression, ast.Call):
            return cls._sdk_name(expression.func, bindings)
        if isinstance(expression, ast.Attribute):
            owner = cls._sdk_name(expression.value, bindings)
            if owner is not None:
                return f"{owner}.{expression.attr}" if owner else expression.attr
        return None

    @staticmethod
    def _reachable(body: list[ast.stmt]) -> set[str]:
        """Only count scenarios called by the executable entry point."""
        functions = {
            f.name: f for f in body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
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
                pending.extend(
                    node.func.id
                    for node in ast.walk(functions[name])
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                )
        return seen


def verify(*, root: Path) -> None:
    """Run the common verification entry point used by documentation, tests and packaging."""
    ContractVerifier(root=root).check(Contract.load(root=root))
