"""Shared preview and apply flow for the terminal interfaces."""

from dataclasses import dataclass

from . import theme
from .adapters.base import Adapter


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
    reload_hints: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return any(edit.before != edit.after for edit in self.edits)


def plan_theme(adapters: tuple[Adapter, ...], colors: dict[str, str]) -> ThemePreview:
    edits = []
    before = []
    after = []
    supported = set()
    reload_hints = set()
    for adapter in adapters:
        settings = {field: colors[field] for field in adapter.fields if field in colors}
        if not settings:
            continue
        edit = adapter.plan_colors(settings)
        old = [color for field in settings for color in adapter.colors(edit.before, field)]
        new = [color for field in settings for color in adapter.colors(edit.after, field)]
        if old != new:
            edits.append(edit)
            if adapter.reload_hint:
                reload_hints.add(adapter.reload_hint)
        before.extend(old)
        after.extend(new)
        supported.update(settings)
    return ThemePreview(tuple(edits), tuple(dict.fromkeys(before)), tuple(dict.fromkeys(after)),
                        len(supported), tuple(sorted(reload_hints)))
