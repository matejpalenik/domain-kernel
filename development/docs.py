"""Prepare the website's reference from implemented Python source."""

import ast
import os
import re
import tomllib
from pathlib import Path

from pydantic import BaseModel

from development.public_api.inspection import Source, Symbol, attribute
from development.public_api.manifest import Contract
from development.public_api.verification import verify


class OperationDocumentation(BaseModel):
    """Call shape and ownership of an implemented operation."""

    name: str
    signature: str
    status: str
    route: str = ""
    purpose: str = ""
    lifecycle: str = ""
    errors: list[str] = []
    limitation: str = ""


def _methods(*, name: str, contract: Contract) -> list[OperationDocumentation]:
    methods: list[OperationDocumentation] = []
    for key, signature in contract.operations.items():
        if key.split(".")[0] != name or key in contract.internal_methods:
            continue
        limitation = contract.provisional.get(key, "")
        status = contract.names[name]
        if limitation:
            status = "experimental" if limitation.startswith("Experimental") else "alpha"
        item = OperationDocumentation(
            name=key, signature=signature, status=status, limitation=limitation
        )
        for task in contract.journeys.values():
            if task.primary == key or key in task.advanced:
                item.route = "primary" if task.primary == key else "advanced"
                item.purpose = task.advanced.get(key, "")
                item.errors = task.errors
                item.lifecycle = task.lifecycle
        methods.append(item)
    return sorted(methods, key=lambda op: (op.route != "primary", op.route != "advanced", op.name))


class FieldDocumentation(BaseModel):
    """An annotation or enum member shown in the reference."""

    name: str
    annotation: str
    default: str = ""
    derived: bool = False


class SymbolDocumentation(BaseModel):
    """One exported symbol and its source-backed documentation."""

    name: str
    kind: str
    signature: str
    description: str
    source: str
    line: int
    fields: list[FieldDocumentation]
    members: list[FieldDocumentation]
    status: str
    extras: list[str]
    methods: list[OperationDocumentation]


class ReferenceDocumentation(BaseModel):
    """The implemented public SDK inventory."""

    symbols: list[SymbolDocumentation]


def reference(*, root: Path) -> ReferenceDocumentation:
    """Read public exports without executing source or planned interface examples."""
    verify(root=root)
    contract = Contract.load(root=root)
    index = Source(root=root)
    symbols: list[SymbolDocumentation] = []
    for name in index.names:
        source, node = index.declaration(path=index.entry, name=name)
        fields, members, initializer = _details(index=index, path=source, node=node)
        if isinstance(node, ast.TypeAlias):
            signature = ast.unparse(node)
            kind = "type alias"
            description = f"Public type alias for {ast.unparse(node.value)}."
        elif isinstance(node, ast.AnnAssign):
            signature = ast.unparse(node)
            kind = "constant"
            description = "Public constant used in SDK calls."
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else ""
            signature = f"{prefix}{name}({ast.unparse(node.args)})"
            if node.returns is not None:
                signature += f" -> {ast.unparse(node.returns)}"
            kind = "function"
            description = ast.get_docstring(node) or ""
        else:
            generic_name = name
            if node.type_params:
                generic_name += f"[{', '.join(ast.unparse(item) for item in node.type_params)}]"
            if initializer is None:
                signature = (
                    f"class {generic_name}({', '.join(ast.unparse(base) for base in node.bases)})"
                )
            else:
                args = ast.unparse(initializer.args)
                parameters = "" if args == "self" else args.removeprefix("self, ")
                signature = f"{generic_name}({parameters})"
            kind = "enum" if members else "class"
            description = ast.get_docstring(node) or ""
        if name in contract.returned:
            signature = f"{name} (returned by the SDK)"
        elif (
            isinstance(node, ast.ClassDef)
            and (overloads := contract.operations.get(f"{name}.__init__"))
            and " / " in overloads
        ):
            signature = "\n".join(
                name + variant.removeprefix("call").removesuffix(" -> None")
                for variant in overloads.split(" / ")
            )
        symbols.append(
            SymbolDocumentation(
                name=name,
                kind=kind,
                signature=signature,
                description=description,
                source=source.relative_to(root).as_posix(),
                line=node.lineno,
                fields=list(fields.values()),
                members=members,
                status=contract.names[name],
                extras=[extra for extra, names in contract.extras.items() if name in names],
                methods=_methods(name=name, contract=contract),
            )
        )
    order = ["candidate", "alpha", "experimental", "internal"]
    return ReferenceDocumentation(
        symbols=sorted(symbols, key=lambda item: (order.index(item.status), item.name))
    )


def _details(
    *, index: Source, path: Path, node: Symbol
) -> tuple[dict[str, FieldDocumentation], list[FieldDocumentation], ast.FunctionDef | None]:
    fields: dict[str, FieldDocumentation] = {}
    members: list[FieldDocumentation] = []
    initializer = None
    if not isinstance(node, ast.ClassDef):
        return fields, members, initializer
    module = index.module(path)
    for base in node.bases:
        ref = base.value if isinstance(base, ast.Subscript) else base
        if not isinstance(ref, ast.Name) or (
            ref.id not in module.imports and ref.id not in module.symbols
        ):
            continue
        parent_path, parent = index.declaration(path=path, name=ref.id)
        inherited, inherited_members, initializer = _details(
            index=index, path=parent_path, node=parent
        )
        if isinstance(base, ast.Subscript) and ref.id == "Definition":
            inherited["body"].annotation = ast.unparse(base.slice)
        fields.update(inherited)
        members.extend(inherited_members)
    is_enum = any(isinstance(base, ast.Name) and base.id == "StrEnum" for base in node.bases)
    for item in node.body:
        if isinstance(item, ast.FunctionDef) and item.name == "__init__":
            initializer = item
        if (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and not item.target.id.startswith("_")
            and item.target.id != "model_config"
        ):
            fields[item.target.id] = FieldDocumentation(
                name=item.target.id,
                annotation=ast.unparse(item.annotation),
                default=attribute(item, constants=module.variables).partition(" = ")[2],
                derived=attribute(item).startswith("derived "),
            )
        if is_enum and isinstance(item, ast.Assign):
            members.extend(
                FieldDocumentation(name=target.id, annotation=ast.unparse(item.value))
                for target in item.targets
                if isinstance(target, ast.Name) and not target.id.startswith("_")
            )
    return fields, members, initializer


class SiteDocumentation(BaseModel):
    """The SDK version and exact source revision used by the website."""

    revision: str
    version: str


class PackageMetadata(BaseModel):
    """Only the package metadata the website needs."""

    version: str


def prepare(*, root: Path) -> None:
    """Write the SDK reference and website build metadata."""
    generated = root / "apps/docs/src/generated"
    generated.mkdir(parents=True, exist_ok=True)
    _ = (generated / "reference.json").write_text(
        reference(root=root).model_dump_json(indent=2) + "\n"
    )
    revision = os.environ.get("DOCS_REVISION", "")
    if re.fullmatch(r"[a-f0-9]{40}", revision) is None:
        raise ValueError("DOCS_REVISION must be a complete Git commit SHA")
    metadata = PackageMetadata.model_validate(
        tomllib.loads((root / "pyproject.toml").read_text())["project"]
    )
    site = SiteDocumentation(revision=revision, version=metadata.version)
    _ = (generated / "site.json").write_text(site.model_dump_json(indent=2) + "\n")


if __name__ == "__main__":
    prepare(root=Path(__file__).resolve().parents[1])
