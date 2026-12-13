"""Discovery source role."""

from __future__ import annotations

from typing import Literal

type SourceRole = Literal["policy", "observed_practice", "template", "reference", "unknown"]
