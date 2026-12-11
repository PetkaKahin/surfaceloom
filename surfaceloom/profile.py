"""Parse portable theme preferences, independent of desktop integrations."""

import re
import tomllib
from pathlib import Path

COLOR = re.compile(r"#[a-fA-F0-9]{6}")

PROFILE_FIELDS = {
    ("selection", "background"): "selection_color",
    ("bar", "background"): "bar_background",
    ("bar", "text"): "bar_text",
    ("popup", "background"): "popup_background",
    ("notification", "background"): "notification_background",
}


def validate_color(field: str, color: str) -> None:
    if not COLOR.fullmatch(color):
        raise ValueError(f"{field} must be a #RRGGBB color")


def read_profile(profile: Path) -> tuple[str, str]:
    with profile.open("rb") as stream:
        data = tomllib.load(stream)
    colors = read_colors(data)
    if len(colors) != 1:
        raise ValueError("Expected one color setting in this profile")
    return next(iter(colors.items()))


def read_colors(data: dict) -> dict[str, str]:
    version = data.get("version")
    if type(version) is not int or version != 1:
        raise ValueError("version must be 1")
    colors = {}
    for section, values in data.items():
        if section == "version":
            continue
        if not isinstance(values, dict) or not values:
            raise ValueError(f"[{section}] must contain a color setting")
        for key, color in values.items():
            field = PROFILE_FIELDS.get((section, key))
            if field is None:
                raise ValueError(f"Unsupported color setting: {section}.{key}")
            if not isinstance(color, str):
                raise ValueError(f"{section}.{key} must be a #RRGGBB color")
            validate_color(f"{section}.{key}", color)
            colors[field] = color.upper()
    if not colors:
        raise ValueError("Expected at least one color setting")
    return colors
