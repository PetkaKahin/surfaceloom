"""Translate a selection color into a QtEngine palette edit."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from ..profile import validate_color
from ..theme import Edit
from .base import DesktopPaths


def _configured_scheme(config_home: Path) -> Path:
    config = config_home / "qtengine" / "config.json"
    if not config.is_file():
        raise ValueError(f"QtEngine configuration is unavailable: {config}")
    settings = json.loads(config.read_bytes())
    theme = settings.get("theme") if isinstance(settings, dict) else None
    scheme = theme.get("colorScheme") if isinstance(theme, dict) else None
    if not isinstance(scheme, str) or not scheme:
        raise ValueError(f"Missing theme.colorScheme in {config}")
    path = Path(scheme).expanduser()
    if not path.is_absolute():
        raise ValueError(f"Expected an absolute theme.colorScheme path in {config}")
    return path


KEYS = {
    "selection_color": ("Selection", "BackgroundNormal"),
    "selection_text": ("Selection", "ForegroundNormal"),
    "window_background": ("Window", "BackgroundNormal"),
    "window_text": ("Window", "ForegroundNormal"),
    "view_background": ("View", "BackgroundNormal"),
    "view_alternate": ("View", "BackgroundAlternate"),
    "view_text": ("View", "ForegroundNormal"),
    "view_link": ("View", "ForegroundLink"),
    "button_background": ("Button", "BackgroundNormal"),
    "button_text": ("Button", "ForegroundNormal"),
    "qt_tooltip_background": ("Tooltip", "BackgroundNormal"),
    "qt_tooltip_text": ("Tooltip", "ForegroundNormal"),
    "header_background": ("Header", "BackgroundNormal"),
    "header_text": ("Header", "ForegroundNormal"),
}
ASSIGNMENT = re.compile(r"([ \t]*([A-Za-z]+)[ \t]*=[ \t]*)([^\r\n]*?)([ \t]*)(\r?\n)?")
RGB = re.compile(r"([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})(\s*,\s*[0-9]{1,3})?")


def _read_colors(content: bytes | None):
    values = {}
    section = None
    for line in (content or b"").decode("utf-8").splitlines():
        if line.lstrip().startswith("["):
            section = line.strip()
        elif section and (item := ASSIGNMENT.fullmatch(line)) and (rgb := RGB.fullmatch(item[3])):
            channels = tuple(map(int, rgb.groups()[:3]))
            if all(channel <= 255 for channel in channels):
                values[section, item[2]] = "#{:02X}{:02X}{:02X}".format(*channels)
    return values


def _set_group_keys(text: str, section: str, settings: dict[str, str], newline: str,
                    *, create: bool) -> str:
    lines = text.splitlines(keepends=True)
    headers = [i for i, line in enumerate(lines) if line.strip() == section]
    if len(headers) > 1:
        raise ValueError(f"Duplicate color palette group {section}")
    if not headers:
        if not create:
            return text
        entries = "".join(f"{key}={value}{newline}" for key, value in settings.items())
        separator = newline if text.endswith("\n") else newline * 2 if text else ""
        return f"{text}{separator}{section}{newline}{entries}"

    start = headers[0] + 1
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    missing = dict(settings)
    for i in range(start, end):
        match = ASSIGNMENT.fullmatch(lines[i])
        if match and match[2] in settings:
            if match[2] not in missing:
                raise ValueError(f"Duplicate {match[2]} in {section}")
            value = missing.pop(match[2])
            if (previous := RGB.fullmatch(match[3])) and previous[4]:
                value += previous[4]
            lines[i] = f'{match[1]}{value}{match[4]}{match[5] or ""}'
    if missing:
        if not lines[start - 1].endswith("\n"):
            lines[start - 1] += newline
        lines[start:start] = [f"{key}={value}{newline}" for key, value in missing.items()]
    return "".join(lines)


@dataclass(frozen=True)
class QtEngineAdapter:
    path: Path

    label: ClassVar[str] = "application_colors"
    fields: ClassVar[tuple[str, ...]] = tuple(KEYS)
    reload_hint: ClassVar[str | None] = "refresh"
    reload_command: ClassVar[tuple[str, ...] | None] = None

    @classmethod
    def detect(cls, paths: DesktopPaths) -> Self | None:
        if not (paths.config / "qtengine/config.json").is_file():
            return None
        return cls.from_scheme(_configured_scheme(paths.config))

    @classmethod
    def from_scheme(cls, path: Path) -> Self:
        return cls(path.resolve(strict=True))

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        if any(any(section.startswith("[Colors:") for section, _ in _read_colors(content))
               for content in (edit.before, edit.after)):
            return cls(edit.path)
        return None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        values = _read_colors(content)
        fields = (field,) if field else self.fields
        return tuple(dict.fromkeys(
            values[section, key]
            for name in fields
            for group, key in (KEYS[name],)
            for section in (f"[Colors:{group}]", f"[Colors:{group}][Inactive]")
            if (section, key) in values
        ))

    def plan(self, field: str, color: str) -> Edit:
        return self.plan_colors({field: color})

    def plan_colors(self, colors: dict[str, str]) -> Edit:
        before = self.path.read_bytes()
        text = before.decode("utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        groups: dict[str, dict[str, str]] = {}
        for field, color in colors.items():
            if field not in self.fields:
                raise ValueError(f"QtEngine does not support {field}")
            validate_color(field, color)
            group, role = KEYS[field]
            rgb = ",".join(str(int(color[index:index + 2], 16)) for index in (1, 3, 5))
            groups.setdefault(group, {})[role] = rgb

        for group, settings in groups.items():
            text = _set_group_keys(text, f"[Colors:{group}]", settings, newline, create=True)
            text = _set_group_keys(text, f"[Colors:{group}][Inactive]", settings, newline, create=False)
        return Edit(self.path, before, text.encode("utf-8"))
