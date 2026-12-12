"""Load the themes bundled with SurfaceLoom."""

import tomllib
from dataclasses import dataclass, field, replace
from importlib.resources import files

from .profile import read_appearance, read_colors


@dataclass(frozen=True)
class Theme:
    name: str
    colors: dict[str, str]
    descriptions: dict[str, str] = field(default_factory=dict)
    appearance: dict[str, int | float] = field(default_factory=dict)
    desktop: str | None = None

    def with_glass(self, primary: float, secondary: float, blur: int | None = None) -> "Theme":
        # A layer's alpha gives HyprGlass its contour. Preserve one alpha unit
        # at the clear endpoint so the whole card still refracts the backdrop.
        card_alpha = max(1 / 255, secondary)
        return replace(self, appearance={
            **self.appearance, "window-acrylic-opacity": primary, "glass-secondary-opacity": secondary,
            "menu-opacity": card_alpha, "popup-opacity": card_alpha,
            "menu-scrim-opacity": min(self.appearance.get("menu-scrim-opacity", 0), secondary / 4),
            **({"glass-blur": blur} if blur is not None else {}),
        })


def themes() -> tuple[Theme, ...]:
    folder = files("surfaceloom").joinpath("themes")
    entries = []
    for resource in sorted(folder.iterdir(), key=lambda item: item.name):
        if resource.name.endswith(".toml") and resource.is_file():
            data = tomllib.loads(resource.read_text(encoding="utf-8"))
            name = data.pop("name", None)
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Missing theme name in {resource.name}")
            desktop = data.pop("desktop", None)
            if desktop not in (None, "hyprland"):
                raise ValueError(f"Unsupported desktop in {resource.name}")
            appearance = read_appearance(data.pop("appearance", {}))
            descriptions = data.pop("description", {})
            if not isinstance(descriptions, dict) or any(
                not isinstance(text, str) or not text.strip() for text in descriptions.values()
            ):
                raise ValueError(f"Invalid descriptions in {resource.name}")
            if type(data.get("version")) is not int or data["version"] != 1:
                raise ValueError(f"Unsupported theme version in {resource.name}")
            if data.keys() == {"version"} and not appearance:
                raise ValueError(f"No settings in {resource.name}")
            entries.append(Theme(name, read_colors(data) if data.keys() != {"version"} else {}, descriptions, appearance, desktop))
    return tuple(entries)
