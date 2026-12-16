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
                module.symbols[node.name] = node
            elif isinstance(node, ast.TypeAlias):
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

    def attribute(self, item: ast.AnnAssign, *, path: Path) -> str:
        """Keep caller defaults, input aliases and derived tags independently of wire metadata."""
        annotation = ast.unparse(item.annotation)
        if isinstance(item.target, ast.Attribute):
            # An initializer expression computes the instance value, not a caller default.
            return annotation
        value = item.value
        if isinstance(value, ast.Call) and ast.unparse(value.func) in {"field", "Field"}:
            options = {k.arg: k.value for k in value.keywords}
            if "init" in options and ast.unparse(options["init"]) in {"False", "not TYPE_CHECKING"}:
                annotation = "derived " + annotation
            for key in ("alias", "validation_alias", "alias_priority"):
                if key in options:
                    annotation += f" {key}={self._expression(options[key], path=path)}"
            if "default_factory" in options:
                return f"{annotation} = factory({ast.unparse(options['default_factory'])})"
            value = options.get("default", next(iter(value.args), None))
        if value is None:
            return annotation
        return f"{annotation} = {self._expression(value, path=path)}"

    def _expression(self, value: ast.expr, *, path: Path) -> str:
        """Follow local and imported constants without executing SDK constructors."""
        if not isinstance(value, ast.Name):
            return ast.unparse(value)
        name = value.id
        module = self.module(path)
        if name in module.imports:
            path, name = self.resolve(path=path, name=name)
            module = self.module(path)
        symbol = module.symbols.get(name)
        expression = (
            symbol.value if isinstance(symbol, ast.AnnAssign) else module.variables.get(name)
        )
        return (
            ast.unparse(expression)
            if isinstance(expression, (ast.Constant, ast.Call))
            else value.id
        )

    @staticmethod
    def public_fields(node: ast.ClassDef) -> Iterator[tuple[str, ast.AnnAssign]]:
        """Read class fields and annotated instance attributes in the initializer's scope."""
        for item in statements(node.body):
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                name = item.target.id
                if not name.startswith("_") and name != "model_config":
                    yield name, item
            elif isinstance(item, ast.FunctionDef) and item.name == "__init__":
                yield from Source._instance_fields(item)

    @staticmethod
    def _instance_fields(initializer: ast.FunctionDef) -> Iterator[tuple[str, ast.AnnAssign]]:
        pending: list[ast.AST] = list(reversed(initializer.body))
        while pending:
            item = pending.pop()
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Attribute):
                target = item.target
                if (
                    isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                    and not target.attr.startswith("_")
                ):
                    yield target.attr, item
            elif not isinstance(
                item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.expr)
            ):
                pending.extend(reversed(list(ast.iter_child_nodes(item))))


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
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._method(path=path, key=name, variants=[node])
        else:
            self._value(path=path, name=name, node=node)

    def _value(
        self, *, path: Path, name: str, node: ast.ClassDef | ast.TypeAlias | ast.AnnAssign
    ) -> None:
        fields: dict[str, str] = {}
        self.values[name] = fields
        if isinstance(node, (ast.ClassDef, ast.TypeAlias)) and node.type_params:
            fields["type_parameters"] = ", ".join(map(ast.unparse, node.type_params))
            self._type_parameters(path=path, origin=name, parameters=node.type_params)
        if isinstance(node, ast.ClassDef):
            if any(ast.unparse(base) in {"Protocol", "typing.Protocol"} for base in node.bases):
                runtime = any(
                    ast.unparse(d) in {"runtime_checkable", "typing.runtime_checkable"}
                    for d in node.decorator_list
                )
                fields["protocol"] = "runtime_checkable" if runtime else "static"
            _ = self._members(name=name, path=path, node=node)
            return
        expr = node.value if isinstance(node, ast.TypeAlias) else node.annotation
        fields["alias"] = ast.unparse(expr)
        if isinstance(node, ast.AnnAssign) and node.value is not None:
            fields["value"] = ast.unparse(node.value)
        self._references(path=path, origin=name, annotation=expr)

    def _type_parameters(
        self, *, path: Path, origin: str, parameters: list[ast.type_param]
    ) -> None:
        for param in parameters:
            if isinstance(param, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec)):
                self.source.module(path).external.add(param.name)
                if param.default_value is not None:
                    self._references(path=path, origin=origin, annotation=param.default_value)
            if isinstance(param, ast.TypeVar) and param.bound is not None:
                self._references(path=path, origin=origin, annotation=param.bound)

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
            self._type_parameters(path=path, origin=key, parameters=method.type_params)
            args = method.args
            parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
            for arg in parameters:
                if arg is not None and arg.annotation is not None:
                    self._references(
                        path=path, origin=f"{key}.{arg.arg}", annotation=arg.annotation
                    )
            if method.returns is not None:
                self._references(path=path, origin=key, annotation=method.returns)

    def _inherit(self, *, name: str, path: Path, node: ast.ClassDef) -> dict[str, bool]:
        fields = self.values[name]
        module = self.source.module(path)
        keyword_only: dict[str, bool] = {}
        for base in node.bases:
            ref = base.value if isinstance(base, ast.Subscript) else base
            if isinstance(ref, ast.Name) and (ref.id in module.imports or ref.id in module.symbols):
                parent_path, parent = self.source.declaration(path=path, name=ref.id)
                if isinstance(parent, ast.ClassDef):
                    keyword_only.update(self._members(name=name, path=parent_path, node=parent))
                    if isinstance(base, ast.Subscript):
                        fields["generic"] = ast.unparse(base.slice)
                        self._references(path=path, origin=name, annotation=base.slice)
        return keyword_only

    def _members(self, *, name: str, path: Path, node: ast.ClassDef) -> dict[str, bool]:
        fields = self.values[name]
        keyword_only = self._inherit(name=name, path=path, node=node)
        methods: dict[str, list[Function]] = {}
        if construction := self._dataclass_role(node=node, keyword_only=keyword_only):
            fields["construction"] = construction
        self._class_metadata(node=node, fields=fields)
        for key, declaration in self.source.public_fields(node):
            fields[key] = self.source.attribute(declaration, path=path)
            self._references(path=path, origin=f"{name}.{key}", annotation=declaration.annotation)
        for item in statements(node.body):
            if isinstance(item, ast.Assign):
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
        return keyword_only

    @staticmethod
    def _class_metadata(*, node: ast.ClassDef, fields: dict[str, str]) -> None:
        """Include inherited input settings and fixed error codes in the public contract."""
        keys = {"alias_generator", "populate_by_name", "validate_by_alias", "validate_by_name"}
        for item in node.body:
            match item:
                case ast.AnnAssign(target=ast.Name(id="model_config"), value=ast.Call() as config):
                    fields.update(
                        (option.arg, ast.unparse(option.value))
                        for option in config.keywords
                        if option.arg in keys
                    )
                case ast.AnnAssign(
                    target=ast.Name(id="_error_code"), value=ast.Constant(value=str(code))
                ):
                    fields["diagnostic_code"] = code
                case ast.FunctionDef(name="__init__") if "code" in fields and "retryable" in fields:
                    if (code := Surface._base_error_code(item)) is not None:
                        fields["diagnostic_code"] = code
                case _:
                    continue

    @staticmethod
    def _base_error_code(initializer: ast.FunctionDef) -> str | None:
        """Some exceptions pass a literal code directly to the base initializer."""
        for statement in initializer.body:
            if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
                continue
            call = statement.value
            if ast.unparse(call.func) != "super().__init__":
                continue
            for option in call.keywords:
                if option.arg == "code" and isinstance(option.value, ast.Constant):
                    return option.value.value if isinstance(option.value.value, str) else None
        return None

    @staticmethod
    def _dataclass_role(*, node: ast.ClassDef, keyword_only: dict[str, bool]) -> str:
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or ast.unparse(decorator.func) != "dataclass":
                continue
            options = {k.arg: ast.unparse(k.value) for k in decorator.keywords}
            mutable = "" if options.get("frozen") == "True" else "mutable "
            keywords = options.get("kw_only") == "True"
            role = mutable + ("keywords" if keywords else "positional")
            # A generated initializer retains the calling convention of each inherited field.
            for name, item in Source.public_fields(node):
                if isinstance(item.target, ast.Name):
                    field_options = Surface._field_options(item.value)
                    if field_options.get("init") == "False":
                        _ = keyword_only.pop(name, None)
                    else:
                        keyword_only[name] = field_options.get("kw_only", str(keywords)) == "True"
            # An explicit initializer has its own independently checked operation.
            if any(isinstance(i, ast.FunctionDef) and i.name == "__init__" for i in node.body):
                return role
            if options.get("init") == "False":
                return mutable + "no generated init"
            overrides = [name for name, mode in keyword_only.items() if mode != keywords]
            return role + " except " + ", ".join(overrides) if overrides else role
        return ""

    @staticmethod
    def _field_options(value: ast.expr | None) -> dict[str | None, str]:
        if isinstance(value, ast.Call) and ast.unparse(value.func) == "field":
            return {k.arg: ast.unparse(k.value) for k in value.keywords}
        return {}
