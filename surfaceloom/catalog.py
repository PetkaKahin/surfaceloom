"""Load the themes bundled with SurfaceLoom."""

import tomllib
from dataclasses import dataclass, field
from importlib.resources import files

from .profile import read_appearance, read_colors


@dataclass(frozen=True)
class Theme:
    name: str
    colors: dict[str, str]
    appearance: dict[str, int | float] = field(default_factory=dict)


def themes() -> tuple[Theme, ...]:
    folder = files("surfaceloom").joinpath("themes")
    entries = []
    for resource in sorted(folder.iterdir(), key=lambda item: item.name):
        if resource.name.endswith(".toml") and resource.is_file():
            data = tomllib.loads(resource.read_text(encoding="utf-8"))
            name = data.pop("name", None)
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Missing theme name in {resource.name}")
            appearance = read_appearance(data.pop("appearance", {}))
            entries.append(Theme(name, read_colors(data), appearance))
    return tuple(entries)
