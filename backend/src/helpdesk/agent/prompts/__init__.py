"""Versioned system prompts. The version goes into traces and evaluation reports (section 8)."""

import re
from dataclasses import dataclass
from importlib import resources

DEFAULT_VERSION = "v3"
_VERSION = re.compile(r"v\d+")


@dataclass(frozen=True, slots=True)
class SystemPrompt:
    version: str
    text: str


def load_prompt_file(name: str) -> str:
    """The text of one prompt file in this folder, as it is."""
    return resources.files(__package__).joinpath(name).read_text(encoding="utf-8")


def load_system_prompt(version: str = DEFAULT_VERSION) -> SystemPrompt:
    """The fixed text of ``system.<version>.md``. It holds no timestamp or id, so that the
    provider's context cache keeps hitting (section 7)."""
    if not _VERSION.fullmatch(version):
        raise ValueError(f"invalid prompt version {version!r}")
    path = resources.files(__package__).joinpath(f"system.{version}.md")
    return SystemPrompt(version, path.read_text(encoding="utf-8").strip())
