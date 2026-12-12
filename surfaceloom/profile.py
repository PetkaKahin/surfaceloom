"""Parse portable theme preferences, independent of desktop integrations."""

import re
import tomllib
from pathlib import Path

COLOR = re.compile(r"#[a-fA-F0-9]{6}")

PROFILE_FIELDS = {
    ("selection", "background"): "selection_color",
    ("selection", "text"): "selection_text",
    ("window", "background"): "window_background",
    ("window", "text"): "window_text",
    ("view", "background"): "view_background",
    ("view", "alternate"): "view_alternate",
    ("view", "text"): "view_text",
    ("view", "link"): "view_link",
    ("button", "background"): "button_background",
    ("button", "text"): "button_text",
    ("qt-tooltip", "background"): "qt_tooltip_background",
    ("qt-tooltip", "text"): "qt_tooltip_text",
    ("header", "background"): "header_background",
    ("header", "text"): "header_text",
    ("bar", "background"): "bar_background",
    ("bar", "text"): "bar_text",
    ("popup", "background"): "popup_background",
    ("notification", "background"): "notification_background",
    ("popup", "text"): "popup_text",
    ("popup", "border"): "popup_border",
    ("notification", "text"): "notification_text",
    ("notification", "border"): "notification_border",
    ("menu", "background"): "menu_background",
    ("menu", "text"): "menu_text",
    ("menu", "border"): "menu_border",
    ("menu", "selected-text"): "menu_selected_text",
    ("menu", "selected-background"): "menu_selected_background",
    ("desktop-tooltip", "background"): "desktop_tooltip_background",
    ("desktop-tooltip", "text"): "desktop_tooltip_text",
    ("desktop-tooltip", "border"): "desktop_tooltip_border",
    ("terminal", "background"): "terminal_background",
    ("terminal", "text"): "terminal_text",
    ("terminal", "cursor"): "terminal_cursor",
    ("terminal", "selection-background"): "terminal_selection_background",
    ("terminal", "selection-text"): "terminal_selection_text",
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


APPEARANCE_FIELDS = {
    "window-radius": (int, 100),
    "window-border-width": (int, 16),
    "glass-blur": (int, 100),
    "glass-secondary-opacity": (float, 1),
    "window-acrylic-opacity": (float, 1),
    "window-open-ms": (int, 1000),
    "window-close-ms": (int, 1000),
    "layer-fade-ms": (int, 1000),
    "control-padding-x": (int, 64),
    "control-padding-y": (int, 64),
    "popup-padding": (int, 64),
    "menu-scrim-opacity": (float, 1),
    "menu-opacity": (float, 1),
    "panel-opacity": (float, 1),
    "popup-opacity": (float, 1),
}


def read_appearance(values: object) -> dict[str, int | float]:
    if not isinstance(values, dict):
        raise ValueError("[appearance] must be a table")
    for field, value in values.items():
        if field not in APPEARANCE_FIELDS:
            raise ValueError(f"Unsupported appearance setting: {field}")
        kind, maximum = APPEARANCE_FIELDS[field]
        types = (int,) if kind is int else (int, float)
        if type(value) not in types or not 0 <= value <= maximum:
            raise ValueError(f"appearance.{field} must be a {kind.__name__} from 0 to {maximum}")
    return dict(values)
