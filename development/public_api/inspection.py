"""Read SDK declarations without importing optional implementations or evaluating annotations."""

from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass, field
from importlib.util import resolve_name
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

type Function = ast.FunctionDef | ast.AsyncFunctionDef
type Symbol = ast.ClassDef | Function | ast.TypeAlias | ast.AnnAssign
type Binding = tuple[Path, str]


def statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Include declarations made visible only to a static consumer."""
    for item in body:
        if isinstance(item, ast.If) and ast.unparse(item.test) in {
            "TYPE_CHECKING",
            "typing.TYPE_CHECKING",
        }:
            yield from item.body
        else:
            yield item


@dataclass
class Module:
    """One parsed source file and the SDK identities bound in that file."""

    external: set[str] = field(default_factory=set)
    symbols: dict[str, Symbol] = field(default_factory=dict)
    imports: dict[str, Binding] = field(default_factory=dict)
    variables: dict[str, ast.expr] = field(default_factory=dict)

    @classmethod
    def read(cls, *, path: Path, src: Path) -> Module:
        """Resolve relative and type-only imports with the same rules as ordinary imports."""
        module = cls()
        parent = ".".join(path.relative_to(src).parent.parts)
        for node in statements(ast.parse(path.read_text(encoding="utf-8")).body):
            if isinstance(node, ast.ImportFrom):
                module._import(node=node, parent=parent, src=src)
            elif isinstance(node, ast.Import):
                module.external.update(
                    alias.asname or alias.name.split(".")[0] for alias in node.names
                )
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                module.external.update(
                    param.name
                    for param in node.type_params
                    if isinstance(param, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec))
                )
                module.symbols[node.name] = node
            elif isinstance(node, ast.TypeAlias):
                module.external.update(
                    param.name
                    for param in node.type_params
                    if isinstance(param, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec))
                )
                module.symbols[node.name.id] = node
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                module.symbols[node.target.id] = node
            elif isinstance(node, ast.Assign):
                for name in node.targets:
                    if isinstance(name, ast.Name):
                        module.variables[name.id] = node.value
        return module

    def _import(self, *, node: ast.ImportFrom, parent: str, src: Path) -> None:
        target = resolve_name("." * node.level + (node.module or ""), parent)
        if target.startswith("domain_kernel."):
            for alias in node.names:
                self.imports[alias.asname or alias.name] = (
                    src / (target.replace(".", "/") + ".py"),
                    alias.name,
                )
        else:
            self.external.update(alias.asname or alias.name for alias in node.names)


@final
class Source:
    """A per-inspection index shared with the documentation builder."""

    def __init__(self, *, root: Path) -> None:
        """Index the explicit public package and load other files only when reached."""
        self.src = root / "src"
        self.entry = self.src / "domain_kernel/__init__.py"
        self._modules: dict[Path, Module] = {}
        exports = self.module(self.entry).variables["__all__"]
        if not isinstance(exports, ast.List):
            raise TypeError("Expected an explicit export list")
        self.names: list[str] = []
        for item in exports.elts:
            if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
                raise TypeError("Unknown export declaration")
            self.names.append(item.value)

    def module(self, path: Path) -> Module:
        """Read a module at most once per inspection."""
        if path not in self._modules:
            self._modules[path] = Module.read(path=path, src=self.src)
        return self._modules[path]

    def resolve(self, *, path: Path, name: str) -> Binding:
        """Follow re-exports to the declaration in this source tree."""
        visited: set[Binding] = set()
        while (path, name) not in visited:
            visited.add((path, name))
            module = self.module(path)
            if name in module.symbols or name in module.variables:
                return path, name
            if name not in module.imports:
                msg = f"Unresolved SDK declaration {name} in {path}"
                raise ValueError(msg)
            path, name = module.imports[name]
        msg = f"Recursive import for {name}"
        raise ValueError(msg)

    def declaration(self, *, path: Path, name: str) -> tuple[Path, Symbol]:
        """Get the source of a named declaration for the reference."""
        path, target = self.resolve(path=path, name=name)
        return path, self.module(path).symbols[target]


def call_shape(method: Function) -> str:
    """Distinguish a coroutine, a generator, a property and a direct call."""
    decorators = {ast.unparse(d) for d in method.decorator_list}
    if "property" in decorators:
        return "read"
    if isinstance(method, ast.AsyncFunctionDef):
        pending: list[ast.AST] = list(method.body)
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Yield | ast.YieldFrom):
                return "async-iterate"
            if not isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
            ):
                pending.extend(ast.iter_child_nodes(node))
        return "await"
    if "classmethod" in decorators:
        return "class"
    if "staticmethod" in decorators:
        return "static"
    return "call"


def operation(method: Function) -> str:
    """Normalize keyword spelling, defaults and results without source locations."""
    args = ast.unparse(method.args)
    args = "" if args in {"self", "cls"} else args.removeprefix("self, ").removeprefix("cls, ")
    result = ast.unparse(method.returns) if method.returns is not None else "?"
    params = (
        "[" + ", ".join(map(ast.unparse, method.type_params)) + "]" if method.type_params else ""
    )
    return f"{call_shape(method)}{params}({args}) -> {result}"


def _dataclass_role(node: ast.ClassDef) -> str:
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == "dataclass":
            options = {k.arg: ast.unparse(k.value) for k in decorator.keywords}
            role = "keywords" if options.get("kw_only") == "True" else "positional"
            return role if options.get("frozen") == "True" else "mutable " + role
    return ""


def attribute(item: ast.AnnAssign, *, constants: dict[str, ast.expr] | None = None) -> str:
    """Keep caller defaults and derived tags independently of wire metadata."""
    annotation = ast.unparse(item.annotation)
    value = item.value
    if isinstance(value, ast.Call) and ast.unparse(value.func) in {"field", "Field"}:
        options = {k.arg: k.value for k in value.keywords}
        if "init" in options and ast.unparse(options["init"]) in {"False", "not TYPE_CHECKING"}:
            annotation = "derived " + annotation
        if "default_factory" in options:
            return f"{annotation} = factory({ast.unparse(options['default_factory'])})"
        value = options.get("default", next(iter(value.args), None))
    if (
        isinstance(value, ast.Name)
        and constants
        and isinstance(constants.get(value.id), ast.Constant)
    ):
        value = constants[value.id]
    return annotation if value is None else f"{annotation} = {ast.unparse(value)}"


@final
class Surface:
    """Follow SDK types in public declarations, including type-only and recursive references."""

    def __init__(self, *, source: Source, returned: set[str]) -> None:
        """Bind nominal identities in the current revision, independent of file layout."""
        self.source = source
        self.returned = returned
        self.public = {name: source.resolve(path=source.entry, name=name) for name in source.names}
        self.roots = {binding: name for name, binding in self.public.items()}
        for name, (_, target) in self.public.items():
            if target != name:
                message = f"Root {name} lost its public identity to {target}"
                raise ValueError(message)
        self.bindings: dict[str, Binding] = {}
        self.values: dict[str, dict[str, str]] = {}
        self.operations: dict[str, str] = {}
        self.implementations: dict[str, str] = {}
        self.owners: dict[str, str] = {}

    def inspect(self, *, names: set[str]) -> None:
        """Traverse only supported roots and their complete reachable type graph."""
        for name in sorted(names):
            self._visit(binding=self.source.resolve(path=self.source.entry, name=name), origin=name)

    @staticmethod
    def _names(annotation: ast.expr) -> Iterator[ast.Name]:
        pending = [annotation]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Subscript) and ast.unparse(node.value) in {
                "Literal",
                "typing.Literal",
            }:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                pending.append(ast.parse(node.value, mode="eval").body)
            elif not isinstance(node, ast.Name):
                pending.extend(
                    child for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)
                )
            if isinstance(node, ast.Name):
                yield node

    def _references(self, *, path: Path, origin: str, annotation: ast.expr) -> None:
        module = self.source.module(path)
        for node in self._names(annotation):
            if node.id == "Any":
                msg = f"{origin} exposes an unbounded type"
                raise ValueError(msg)
            if node.id in module.imports or node.id in module.symbols:
                binding = self.source.resolve(path=path, name=node.id)
                # Compare the identity at this edge even if both targets were visited already.
                if node.id in module.imports and self.public.get(node.id, binding) != binding:
                    msg = f"{origin} rebinds {node.id} to {binding[1]}"
                    raise ValueError(msg)
                self._visit(binding=binding, origin=origin)
            elif node.id in module.variables:
                self._type_variable(path=path, name=node.id, origin=origin)
            elif node.id in self.public or (
                node.id not in module.external and not hasattr(builtins, node.id)
            ):
                msg = f"{origin} uses unresolved public type {node.id}"
                raise ValueError(msg)

    def _type_variable(self, *, path: Path, name: str, origin: str) -> None:
        variable = self.source.module(path).variables[name]
        if not isinstance(variable, ast.Call) or ast.unparse(variable.func) != "TypeVar":
            message = f"{origin} references unrecognized type {name}"
            raise ValueError(message)
        if name in self.values:
            return
        self.values[name] = {"typevar": ast.unparse(variable)}
        self.owners[name] = origin
        for arg in variable.keywords:
            if arg.arg in {"bound", "default"}:
                self._references(path=path, origin=origin, annotation=arg.value)

    def _visit(self, *, binding: Binding, origin: str) -> None:
        path, target = binding
        name = self.roots.get(binding, target)
        if name in self.roots.values() and binding not in self.roots:
            name = f"nested.{target}"
        if name in self.bindings:
            if self.bindings[name] != binding:
                msg = f"{origin} changes the identity of {name}"
                raise ValueError(msg)
            return
        if (
            target.startswith("_")
            or target.endswith(("Transaction", "Repository", "UnitOfWorkFactory"))
            or (
                "infrastructure" in path.relative_to(self.source.src).parts
                and binding not in self.roots
            )
        ):
            msg = f"{origin} exposes internal type {target}"
            raise ValueError(msg)
        self.bindings[name] = binding
        self.owners[name] = origin
        node = self.source.module(path).symbols.get(target)
        if node is None:
            msg = f"{origin} has unresolved type {name}"
            raise ValueError(msg)
        if isinstance(node, ast.ClassDef):
            self.values[name] = {}
            self._members(name=name, path=path, node=node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._method(path=path, key=name, variants=[node])
        else:
            expr = node.value if isinstance(node, ast.TypeAlias) else node.annotation
            self.values[name] = {"alias": ast.unparse(expr)}
            if isinstance(node, ast.AnnAssign) and node.value is not None:
                self.values[name]["value"] = ast.unparse(node.value)
            self._references(path=path, origin=name, annotation=expr)

    def _method(
        self,
        *,
        path: Path,
        key: str,
        variants: list[Function],
        implementation: Function | None = None,
    ) -> None:
        overloads = [
            f for f in variants if any(ast.unparse(d) == "overload" for d in f.decorator_list)
        ]
        signatures = overloads or variants[-1:]
        self.operations[key] = " / ".join(operation(method) for method in signatures)
        if overloads and implementation is not None and implementation not in overloads:
            self.implementations[key] = operation(implementation)
        for method in variants:
            for param in method.type_params:
                if isinstance(param, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec)):
                    self.source.module(path).external.add(param.name)
                if isinstance(param, ast.TypeVar) and param.bound is not None:
                    self._references(path=path, origin=key, annotation=param.bound)
            args = method.args
            parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
            for arg in parameters:
                if arg is not None and arg.annotation is not None:
                    self._references(
                        path=path, origin=f"{key}.{arg.arg}", annotation=arg.annotation
                    )
            if method.returns is not None:
                self._references(path=path, origin=key, annotation=method.returns)

    def _inherit(self, *, name: str, path: Path, node: ast.ClassDef) -> None:
        fields = self.values[name]
        module = self.source.module(path)
        for base in node.bases:
            ref = base.value if isinstance(base, ast.Subscript) else base
            if isinstance(ref, ast.Name) and (ref.id in module.imports or ref.id in module.symbols):
                parent_path, parent = self.source.declaration(path=path, name=ref.id)
                if isinstance(parent, ast.ClassDef):
                    self._members(name=name, path=parent_path, node=parent)
                    if isinstance(base, ast.Subscript):
                        fields["generic"] = ast.unparse(base.slice)
                        self._references(path=path, origin=name, annotation=base.slice)

    def _members(self, *, name: str, path: Path, node: ast.ClassDef) -> None:
        fields = self.values[name]
        self._inherit(name=name, path=path, node=node)
        methods: dict[str, list[Function]] = {}
        if construction := _dataclass_role(node):
            fields["construction"] = construction
        for item in statements(node.body):
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                key = item.target.id
                if not key.startswith("_") and key != "model_config":
                    fields[key] = attribute(item, constants=self.source.module(path).variables)
                    self._references(path=path, origin=f"{name}.{key}", annotation=item.annotation)
            elif isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name) and not target.id.startswith("_"):
                        fields[target.id] = ast.unparse(item.value)
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                not item.name.startswith("_")
                or item.name == "__call__"
                or (item.name == "__init__" and name not in self.returned)
            ):
                methods.setdefault(item.name, []).append(item)
        for member, variants in methods.items():
            # Type-only Pydantic constructors describe overloads without replacing __init__.
            self._method(
                path=path,
                key=f"{name}.{member}",
                variants=variants,
                implementation=next((v for v in reversed(variants) if v in node.body), None),
            )
