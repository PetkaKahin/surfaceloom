"""Registry of the built-in desktop adapters."""

from pathlib import Path

from ..theme import Edit
from .base import Adapter, DesktopPaths
from .ghostty import GhosttyAdapter
from .hyprland import HyprlandAdapter
from .omarchy import OmarchyShellAdapter
from .qtengine import QtEngineAdapter

BUILTIN_ADAPTERS: tuple[type[Adapter], ...] = (QtEngineAdapter, OmarchyShellAdapter, GhosttyAdapter, HyprlandAdapter)


def discover(paths: DesktopPaths | None = None) -> tuple[Adapter, ...]:
    paths = paths or DesktopPaths.current()
    targets = []
    for adapter in BUILTIN_ADAPTERS:
        try:
            target = adapter.detect(paths)
        except (OSError, ValueError):
            continue
        if target is not None:
            targets.append(target)
    return tuple(targets)


def for_field(field: str, *, scheme: Path | None = None) -> Adapter:
    if scheme is not None:
        if field not in QtEngineAdapter.fields:
            raise ValueError("--scheme is only supported for Qt color settings")
        return QtEngineAdapter.from_scheme(scheme)

    paths = DesktopPaths.current()
    for adapter in BUILTIN_ADAPTERS:
        if field in adapter.fields:
            target = adapter.detect(paths)
            if target is not None:
                return target
    raise ValueError(f"No available adapter supports {field}")


def for_snapshot(edit: Edit, active: dict[Path, Adapter]) -> Adapter | None:
    if edit.path in active:
        return active[edit.path]
    for adapter in BUILTIN_ADAPTERS:
        target = adapter.for_snapshot(edit)
        if target is not None:
            return target
    return None
