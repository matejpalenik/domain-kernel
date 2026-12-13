"""Load the bundled discovery prompt set without changing its rendered bytes."""

from __future__ import annotations

from functools import cache
from importlib.resources import files
from string import Template
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from collections.abc import Mapping


@final
class PromptLoader:
    """Load UTF-8 Markdown and substitute explicit SDK-selected template values."""

    @staticmethod
    @cache
    def _source(*, name: str) -> str:
        """Read the original prompt set with LF line endings and no file terminator."""
        content = files(anchor="domain_kernel.discovery.application").joinpath(
            "prompts", "v1", name
        )
        return content.read_text(encoding="utf-8").removesuffix("\n")

    @staticmethod
    def read(*, name: str, suffix: str = "") -> str:
        """Read a bundled prompt, including any trailing whitespace required on the wire."""
        return PromptLoader._source(name=name) + suffix

    @staticmethod
    def render(*, name: str, values: Mapping[str, str], suffix: str = "") -> str:
        """Render a bundled template and fail if a required placeholder is missing."""
        return Template(PromptLoader._source(name=name)).substitute(values) + suffix
