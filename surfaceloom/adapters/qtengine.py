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


ACTIVE = "[Colors:Selection]"
INACTIVE = "[Colors:Selection][Inactive]"
BACKGROUND = re.compile(r"(\s*BackgroundNormal\s*=\s*)([^\r\n]*?)([ \t]*)(\r?\n)?")


def _selection_lines(lines):
    section = None
    for index, line in enumerate(lines):
        if line.lstrip().startswith("["):
            section = line.strip()
        if section in (ACTIVE, INACTIVE) and (match := BACKGROUND.fullmatch(line)):
            yield index, section, match


def _selection_colors(content: bytes) -> tuple[str, ...]:
    colors = {}
    for _, section, match in _selection_lines(content.decode("utf-8").splitlines()):
        rgb = match[2].split(",")
        if len(rgb) == 3 and all(re.fullmatch(r"\s*[0-9]{1,3}\s*", channel) for channel in rgb):
            values = tuple(map(int, rgb))
            if all(value <= 255 for value in values):
                colors[section] = "#{:02X}{:02X}{:02X}".format(*values)
    return tuple(dict.fromkeys(colors[section] for section in (ACTIVE, INACTIVE) if section in colors))


def _plan_selection(path: Path, color: str) -> Edit:
    path = path.resolve(strict=True)
    before = path.read_bytes()
    lines = before.decode("utf-8").splitlines(keepends=True)
    rgb = ",".join(str(int(color[index:index + 2], 16)) for index in (1, 3, 5))
    seen = set()

    for index, section, match in _selection_lines(lines):
        if section in seen:
            raise ValueError(f"Duplicate BackgroundNormal in {section} in {path}")
        prefix, _, spacing, newline = match.groups()
        seen.add(section)
        lines[index] = prefix + rgb + spacing + (newline or "")

    if ACTIVE not in seen:
        raise ValueError(f"Missing BackgroundNormal in {ACTIVE} in {path}")
    return Edit(path, before, "".join(lines).encode("utf-8"))


@dataclass(frozen=True)
class QtEngineAdapter:
    path: Path

    label: ClassVar[str] = "application_colors"
    fields: ClassVar[tuple[str, ...]] = ("selection_color",)
    reload_hint: ClassVar[str | None] = "refresh"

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
        if any(_selection_colors(content or b"") for content in (edit.before, edit.after)):
            return cls(edit.path)
        return None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        return _selection_colors(content or b"")

    def plan(self, field: str, color: str) -> Edit:
        if field not in self.fields:
            raise ValueError(f"QtEngine does not support {field}")
        validate_color(field, color)
        return _plan_selection(self.path, color)

    def plan_colors(self, colors: dict[str, str]) -> Edit:
        if colors.keys() != set(self.fields):
            raise ValueError("QtEngine expects a selection color")
        return self.plan("selection_color", colors["selection_color"])
