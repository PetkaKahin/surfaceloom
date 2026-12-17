"""Shared preview and apply flow for the terminal interfaces."""

import subprocess
from dataclasses import dataclass

from . import adapters, catalog, theme
from .adapters.hyprland import HyprlandAdapter
from .adapters.base import Adapter, AppearanceAdapter


@dataclass(frozen=True)
class ColorPreview:
    edit: theme.Edit
    before: tuple[str, ...]
    after: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return self.before != self.after

    def apply(self) -> bool:
        return self.changed and theme.apply(self.edit)


def plan_color(adapter: Adapter, field: str, color: str) -> ColorPreview:
    edit = adapter.plan(field, color)
    return ColorPreview(edit, adapter.colors(edit.before, field), adapter.colors(edit.after, field))


@dataclass(frozen=True)
class ThemePreview:
    edits: tuple[theme.Edit, ...]
    before: tuple[str, ...]
    after: tuple[str, ...]
    supported: int
    targets: tuple[Adapter, ...]

    @property
    def changed(self) -> bool:
        return any(edit.before != edit.after for edit in self.edits)


def plan_theme(adapters: tuple[Adapter, ...], colors: dict[str, str],
               appearance: dict[str, int | float] | None = None) -> ThemePreview:
    appearance = appearance or {}
    edits = []
    before = []
    after = []
    supported = set()
    targets = []
    for adapter in adapters:
        settings = {field: colors[field] for field in adapter.fields if field in colors}
        values = {}
        if isinstance(adapter, AppearanceAdapter):
            values = {field: appearance[field] for field in adapter.appearance_fields if field in appearance}
        if not settings and not values:
            continue
        edit = adapter.plan_appearance(settings, values) if values else adapter.plan_colors(settings)
        old = [color for field in settings for color in adapter.colors(edit.before, field)]
        new = [color for field in settings for color in adapter.colors(edit.after, field)]
        if old != new or (values and edit.before != edit.after):
            edits.append(edit)
            targets.append(adapter)
        before.extend(old)
        after.extend(new)
        supported.update(settings)
        supported.update(values)
    return ThemePreview(tuple(edits), tuple(dict.fromkeys(before)), tuple(dict.fromkeys(after)),
                        len(supported), tuple(targets))

def plan_catalog_theme(adapters: tuple[Adapter, ...], item: catalog.Theme) -> ThemePreview:
    if item.desktop == "hyprland" and not any(isinstance(adapter, HyprlandAdapter) for adapter in adapters):
        adapters = ()
    return plan_theme(adapters, item.colors, item.appearance)


def refresh(targets: tuple[Adapter, ...]) -> tuple[str, ...]:
    hints = set()
    for target in targets:
        if target.reload_command:
            try:
                result = subprocess.run(target.reload_command, check=True, timeout=3,
                                        capture_output=True, text=True)
                if isinstance(target, HyprlandAdapter):
                    errors = subprocess.check_output(["hyprctl", "configerrors"], text=True, timeout=3)
                    if result.stdout.strip() == "ok" and not errors.strip():
                        continue
                else:
                    continue
            except (OSError, subprocess.SubprocessError):
                pass
        if target.reload_hint:
            hints.add(target.reload_hint)
    return tuple(sorted(hints))


def refresh_restored(edits: tuple[theme.Edit, ...]) -> tuple[str, ...]:
    paths = {edit.path for edit in edits if edit.before != edit.after}
    if not paths:
        return ()
    return refresh(tuple(target for target in adapters.discover() if target.path in paths))
