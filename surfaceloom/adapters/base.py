"""Contract for a detected integration with a desktop component."""

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol, Self, runtime_checkable

from ..theme import Edit, xdg_home


@dataclass(frozen=True)
class DesktopPaths:
    home: Path
    config: Path

    @classmethod
    def current(cls) -> Self:
        return cls(Path.home(), xdg_home("XDG_CONFIG_HOME", ".config"))


class Adapter(Protocol):
    """Describe editable fields and plan changes without writing files."""

    label: ClassVar[str]
    fields: ClassVar[tuple[str, ...]]
    reload_hint: ClassVar[str | None]
    reload_command: ClassVar[tuple[str, ...] | None]
    @property
    def path(self) -> Path: ...

    @classmethod
    def detect(cls, paths: DesktopPaths) -> Self | None: ...

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        """Recognize saved snapshots when the original target is unavailable."""
        ...

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]: ...

    def plan(self, field: str, color: str) -> Edit: ...

    def plan_colors(self, colors: dict[str, str]) -> Edit: ...




@runtime_checkable
class AppearanceAdapter(Protocol):
    @property
    def appearance_fields(self) -> tuple[str, ...]: ...

    def plan_appearance(self, colors: dict[str, str], values: dict[str, int | float]) -> Edit: ...
