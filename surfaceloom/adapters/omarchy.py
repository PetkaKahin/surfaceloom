"""Edit the machine-level overrides read by Omarchy Shell."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from ..profile import COLOR, read_appearance, validate_color
from ..theme import Edit, read_scheme
from .base import DesktopPaths

# Omarchy Shell reads these files under HOME even with XDG overrides.
KEYS = {
    "bar_background": ("bar", "background"),
    "bar_text": ("bar", "text"),
    "popup_background": ("popups", "background"),
    "notification_background": ("notifications", "background"),
    "popup_text": ("popups", "text"),
    "popup_border": ("popups", "border"),
    "notification_text": ("notifications", "text"),
    "notification_border": ("notifications", "border"),
    "menu_background": ("menu", "background"),
    "menu_text": ("menu", "text"),
    "menu_border": ("menu", "border"),
    "menu_selected_text": ("menu", "selected-text"),
    "menu_selected_background": ("menu", "selected-background"),
    "desktop_tooltip_background": ("tooltip", "background"),
    "desktop_tooltip_text": ("tooltip", "text"),
    "desktop_tooltip_border": ("tooltip", "border"),
}
APPEARANCE_KEYS = {
    "control-padding-x": ("spacing", "control-padding-x"),
    "control-padding-y": ("spacing", "control-padding-y"),
    "popup-padding": ("spacing", "popup-padding"),
    "panel-opacity": ("bar", "background-alpha"),
    "menu-scrim-opacity": ("menu", "scrim-alpha"),
    "menu-opacity": ("menu", "background-alpha"),
    "popup-opacity": ("popups", "background-alpha"),
}
HEADER = re.compile(r"[ \t]*\[([a-zA-Z0-9_-]+)\][ \t]*(?:#[^\r\n]*)?(?:\r?\n)?")
KEY = re.compile(r"([ \t]*([a-zA-Z0-9_-]+)[ \t]*=[ \t]*)(.*?)(\r?\n)?")
VALUE = re.compile(r"""(?:"([^"]+)"|'([^']+)'|([^#]*?))([ \t]*(?:#.*)?)""")


def theme_path(home: Path) -> Path:
    return home / ".local/state/omarchy/current/theme"


def _parse_lines(lines):
    section = None
    for index, line in enumerate(lines):
        if header := HEADER.fullmatch(line):
            section = header[1]
        elif assignment := KEY.fullmatch(line):
            value = VALUE.fullmatch(assignment[3])
            if value:
                yield section, index, assignment, value


def _values(content: bytes | None):
    return {
        (section, assignment[2]): value[1] or value[2] or value[3]
        for section, _, assignment, value in _parse_lines((content or b"").decode("utf-8").splitlines())
    }


def _fallback_colors(home: Path):
    directory = theme_path(home)
    shell = _values((directory / "shell.toml").read_bytes())
    colors_file = directory / "colors.toml"
    colors = _values(colors_file.read_bytes()) if colors_file.is_file() else {}
    foreground = colors.get((None, "foreground")) or colors.get((None, "color7")) or "#CACCCC"
    background = colors.get((None, "background")) or colors.get((None, "color0")) or "#101315"
    return {key: shell.get(key) or (foreground if key[1] == "text" else background)
            for key in KEYS.values()}


def _set_value(before: bytes | None, section: str, key: str, literal: str) -> bytes:
    text = (before or b"").decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    found = [(index, assignment, value)
             for current, index, assignment, value in _parse_lines(lines)
             if (current, assignment[2]) == (section, key)]
    if found:
        for index, assignment, value in found:
            lines[index] = f'{assignment[1]}{literal}{value[4]}{assignment[4] or ""}'
    else:
        headers = [index for index, line in enumerate(lines)
                   if (match := HEADER.fullmatch(line)) and match[1] == section]
        line = f'{key} = {literal}{newline}'
        if headers:
            index = headers[-1]
            if not lines[index].endswith("\n"):
                lines[index] += newline
            lines.insert(index + 1, line)
        else:
            separator = newline if text.endswith("\n") else newline * 2 if text else ""
            lines.append(f"{separator}[{section}]{newline}{line}")
    return "".join(lines).encode("utf-8")


@dataclass(frozen=True)
class OmarchyShellAdapter:
    path: Path
    fallback_colors: dict[tuple[str, str], str]

    label: ClassVar[str] = "desktop_colors"
    fields: ClassVar[tuple[str, ...]] = tuple(KEYS)
    appearance_fields: ClassVar[tuple[str, ...]] = tuple(APPEARANCE_KEYS)
    reload_hint: ClassVar[str | None] = None
    reload_command: ClassVar[tuple[str, ...] | None] = None

    @classmethod
    def detect(cls, paths: DesktopPaths) -> Self | None:
        parent = paths.home / ".config/omarchy"
        if parent.is_dir() and (theme_path(paths.home) / "shell.toml").is_file():
            return cls((parent / "shell.toml").resolve(), _fallback_colors(paths.home))
        return None

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        # Without the detected shell, there is no active theme to resolve inherited colors.
        return None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        effective = {**self.fallback_colors, **_values(content)}
        fields = (field,) if field else self.fields
        return tuple(dict.fromkeys(
            color.upper() for name in fields
            if (color := effective[KEYS[name]]) and COLOR.fullmatch(color)
        ))

    def plan(self, field: str, color: str) -> Edit:
        return self.plan_colors({field: color})

    def plan_colors(self, colors: dict[str, str]) -> Edit:
        return self.plan_appearance(colors, {})

    def plan_appearance(self, colors: dict[str, str], values: dict[str, int | float]) -> Edit:
        before = read_scheme(self.path)
        after = before
        for field, color in colors.items():
            if field not in self.fields:
                raise ValueError(f"Omarchy Shell does not support {field}")
            validate_color(field, color)
            if self.colors(after, field) != (color.upper(),):
                after = _set_value(after, *KEYS[field], f'"{color}"')
        for field, value in read_appearance(values).items():
            # Omarchy's shell parser expects a decimal number, including for tiny alpha values.
            literal = str(value) if type(value) is int else format(value, ".15f").rstrip("0").rstrip(".")
            current = _values(after).get(APPEARANCE_KEYS[field])
            try:
                unchanged = current is not None and float(current) == float(literal)
            except ValueError:
                unchanged = False
            if not unchanged:
                after = _set_value(after, *APPEARANCE_KEYS[field], literal)
        return Edit(self.path, before, after)
