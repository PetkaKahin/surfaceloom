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
