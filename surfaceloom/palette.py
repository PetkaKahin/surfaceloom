"""The editable surfaces offered by built-in theme adapters."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import omarchy, qtengine, theme

PROFILE_FIELDS = {
    ("selection", "background"): "selection_color",
    ("bar", "background"): "bar_background",
    ("bar", "text"): "bar_text",
    ("popup", "background"): "popup_background",
    ("notification", "background"): "notification_background",
}


@dataclass(frozen=True)
class Palette:
    label: str
    path: Path
    fields: tuple[str, ...]
    fallback: dict[tuple[str, str], str] | None = None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        if self.fallback is None:
            return qtengine.selection_colors(content or b"")
        effective = {**self.fallback, **omarchy.values(content)}
        fields = (field,) if field else self.fields
        return tuple(dict.fromkeys(
            color.upper() for name in fields
            if (color := effective[omarchy.KEYS[name]]) and omarchy.HEX.fullmatch(color)
        ))

    def plan(self, field: str, color: str) -> theme.Edit:
        if field not in self.fields or not omarchy.HEX.fullmatch(color):
            raise ValueError(f"Invalid color setting: {field}")
        if self.fallback is None:
            return qtengine.plan_selection(self.path, color)
        return omarchy.plan_color(self.path, field, color)


def discover(home: Path | None = None) -> tuple[Palette, ...]:
    home = home or Path.home()
    palettes = []
    config = theme.xdg_home("XDG_CONFIG_HOME", ".config")
    if (config / "qtengine/config.json").is_file():
        try:
            scheme = qtengine.configured_scheme(config)
            if scheme.is_file():
                palettes.append(qt_palette(scheme))
        except (OSError, ValueError):
            pass
    try:
        if shell := omarchy.configured_shell(home):
            palettes.append(Palette("desktop_colors", shell, tuple(omarchy.KEYS), omarchy.fallback_colors(home)))
    except (OSError, ValueError):
        pass
    return tuple(palettes)


def qt_palette(scheme: Path) -> Palette:
    return Palette("application_colors", scheme.resolve(strict=True), ("selection_color",))


def read_profile(profile: Path) -> tuple[str, str]:
    with profile.open("rb") as stream:
        data = tomllib.load(stream)
    version = data.pop("version", None)
    if type(version) is not int or version != 1:
        raise ValueError("version must be 1")
    if len(data) != 1:
        raise ValueError("Expected one color setting in this profile")
    section, values = next(iter(data.items()))
    if not isinstance(values, dict) or len(values) != 1:
        raise ValueError(f"[{section}] must contain one color setting")
    key, color = next(iter(values.items()))
    field = PROFILE_FIELDS.get((section, key))
    if field is None:
        raise ValueError(f"Unsupported color setting: {section}.{key}")
    if not isinstance(color, str) or not omarchy.HEX.fullmatch(color):
        raise ValueError(f"{section}.{key} must be a #RRGGBB color")
    return field, color.upper()
