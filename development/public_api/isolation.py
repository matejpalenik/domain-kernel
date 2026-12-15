"""Run in a fresh installed Python interpreter for each stage of the core import."""

import sys
from importlib import import_module

_FORBIDDEN = frozenset(
    {
        "litellm",
        "langgraph",
        "openai",
        "docling",
        "docling_core",
        "linkml_runtime",
        "rdflib",
        "pyshacl",
        "jpype",
        "jnius",
        "py4j",
        "rapidfuzz",
        "sqlite3",
        "aiosqlite",
        "psycopg",
        "sqlalchemy",
        "openpyxl",
        "duckdb",
        "boto3",
        "botocore",
        "httpx",
        "yaml",
    }
)


def _reject_process(event: str, _args: tuple[object, ...]) -> None:
    """Reject worker launches, including a private Java executable, before they run."""
    if event in {"subprocess.Popen", "os.posix_spawn", "os.spawn", "os.exec", "os.system"}:
        message = f"Unexpected process launch during cold import: {event}"
        raise RuntimeError(message)


def check_imports(*, stage: str) -> None:
    """Fail on the actual optional runtimes, allowing SDK adapter declarations."""
    sys.addaudithook(_reject_process)
    package = import_module("domain_kernel")
    for symbol in stage.split(","):
        if symbol and getattr(package, symbol) is None:
            raise ValueError("Missing public contract")
    loaded = _FORBIDDEN.intersection(sys.modules)
    if loaded:
        message = f"Unexpected runtime imports for {stage or 'root'} {sorted(loaded)}"
        raise RuntimeError(message)
    _ = sys.stdout.write(
        f"Cold import {stage or 'root'} loaded no forbidden modules or child processes.\n"
    )


if __name__ == "__main__":
    check_imports(stage=sys.argv[1])
