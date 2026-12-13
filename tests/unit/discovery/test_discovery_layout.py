"""Enforce the discovery slice's module ownership and function documentation."""

import ast

from tests.support.repository_root import REPOSITORY_ROOT


def test_discovery_types_and_functions_have_named_owners() -> None:
    discovery = REPOSITORY_ROOT / "src/domain_kernel/discovery"
    violations: list[str] = []
    for path in discovery.rglob("*.py"):
        module = path.relative_to(discovery)
        tree = ast.parse(path.read_text())
        types = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            or (isinstance(node, ast.TypeAlias) and not node.name.id.startswith("_"))
        ]
        if len(types) > 1:
            violations.append(f"{module} declares multiple production types")

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node in tree.body:
                    violations.append(f"{module}:{node.lineno} has no owner")
                if ast.get_docstring(node) is None:
                    violations.append(f"{module}:{node.lineno} lacks a docstring")

    assert not violations, "\n".join(violations)


def test_discovery_application_classes_are_documented_and_policies_are_named() -> None:
    application = REPOSITORY_ROOT / "src/domain_kernel/discovery/application"
    violations: list[str] = []
    for path in application.rglob("*.py"):
        module = path.relative_to(application)
        tree = ast.parse(path.read_text())
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue

            if ast.get_docstring(node) is None:
                violations.append(f"{module}:{node.lineno} lacks a class docstring")

            if module.parts[0] == "policies" and (
                not node.name.endswith("Policy") or not module.stem.endswith("_policy")
            ):
                violations.append(f"{module}:{node.lineno} must name its policy explicitly")

    assert not violations, "\n".join(violations)
