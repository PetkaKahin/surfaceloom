"""Style the Ghostty palette included by an active Omarchy theme."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from ..profile import read_appearance, validate_color
from ..theme import Edit
from .base import DesktopPaths

KEYS = {
    "terminal_background": "background",
    "terminal_text": "foreground",
    "terminal_cursor": "cursor-color",
    "terminal_selection_background": "selection-background",
    "terminal_selection_text": "selection-foreground",
}
ASSIGNMENT = re.compile(r"([ \t]*([a-z-]+)[ \t]*=[ \t]*)([^\r\n]*?)([ \t]*)(\r?\n)?")
HEX = re.compile(r"#?([a-fA-F0-9]{6})")


@dataclass(frozen=True)
class GhosttyAdapter:
    path: Path

    label: ClassVar[str] = "terminal_colors"
    fields: ClassVar[tuple[str, ...]] = tuple(KEYS)
    appearance_fields: ClassVar[tuple[str, ...]] = ("window-acrylic-opacity",)
    reload_hint: ClassVar[str | None] = "refresh_ghostty"
    reload_command: ClassVar[tuple[str, ...]] = (
        "systemctl", "--user", "reload", "app-com.mitchellh.ghostty.service",
    )

    @classmethod
    def detect(cls, paths: DesktopPaths) -> Self | None:
        directory = paths.config / "ghostty"
        active = paths.home / ".local/state/omarchy/current/theme/ghostty.conf"
        if not active.is_file():
            return None
        includes = []
        for config in (directory / "config.ghostty", directory / "config"):
            if not config.is_file():
                continue
            for line in config.read_text().splitlines():
                match = ASSIGNMENT.fullmatch(line)
                if match and match[2] == "config-file":
                    value = match[3].removeprefix("?").strip('"')
                    path = paths.home / value[2:] if value.startswith("~/") else directory / value
                    includes.append(path.resolve())
        if includes != [active.resolve()]:
            return None
        if any(match[2] == "config-file"
               for line in active.read_text().splitlines() if (match := ASSIGNMENT.fullmatch(line))):
            return None
        return cls(active.resolve())

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        if edit.path.name == "ghostty.conf" and cls(edit.path).colors(edit.before):
            return cls(edit.path)
        return None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        values = {}
        for line in (content or b"").decode("utf-8").splitlines():
            if (match := ASSIGNMENT.fullmatch(line)) and (color := HEX.fullmatch(match[3])):
                values[match[2]] = "#" + color[1].upper()
        fields = (field,) if field else self.fields
        return tuple(dict.fromkeys(values[KEYS[name]] for name in fields if KEYS[name] in values))

    def plan(self, field: str, color: str) -> Edit:
        return self.plan_colors({field: color})

    def plan_colors(self, colors: dict[str, str]) -> Edit:
        return self.plan_appearance(colors, {})

    def plan_appearance(self, colors: dict[str, str], values: dict[str, int | float]) -> Edit:
        if values.keys() - set(self.appearance_fields):
            raise ValueError("Unsupported Ghostty appearance setting")
        read_appearance(values)
        before = self.path.read_bytes()
        settings = {}
        if "window-acrylic-opacity" in values:
            settings["background-opacity"] = format(values["window-acrylic-opacity"], "g")
            settings["background-blur"] = "true"
        for field, color in colors.items():
            if field not in self.fields:
                raise ValueError(f"Ghostty does not support {field}")
            validate_color(field, color)
            settings[KEYS[field]] = color
        text = before.decode("utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.splitlines(keepends=True)
        seen = set()
        for index, line in enumerate(lines):
            if (match := ASSIGNMENT.fullmatch(line)) and match[2] in settings:
                key = match[2]
                lines[index] = f'{match[1]}{settings[key]}{match[4]}{match[5] or ""}'
                seen.add(key)
        missing = [f"{key} = {color}{newline}" for key, color in settings.items() if key not in seen]
        css = Path("/usr/share/omarchy/default/gtk/glass.css")
        if values and css.is_file():
            css_line = f"gtk-custom-css = {css}"
            if css_line not in text.splitlines():
                missing.append(css_line + newline)
        if missing and lines and not lines[-1].endswith("\n"):
            lines[-1] += newline
        return Edit(self.path, before, "".join(lines + missing).encode("utf-8"))
