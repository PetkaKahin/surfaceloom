"""Window decoration and motion for Hyprland's Lua configuration."""

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from ..profile import read_appearance
from ..theme import Edit
from .base import DesktopPaths

BEGIN = "-- BEGIN SurfaceLoom"
END = "-- END SurfaceLoom"
BLOCK = re.compile(r"(?ms)^" + BEGIN + r"\n.*?^" + END + r"\n?")


@dataclass(frozen=True)
class HyprlandAdapter:
    path: Path

    label: ClassVar[str] = "window_motion"
    fields: ClassVar[tuple[str, ...]] = ()
    appearance_fields: ClassVar[tuple[str, ...]] = (
        "window-radius", "window-border-width", "window-acrylic-opacity", "window-open-ms", "window-close-ms", "layer-fade-ms",
    )
    reload_hint: ClassVar[str] = "refresh_hyprland"
    reload_command: ClassVar[tuple[str, ...]] = ("hyprctl", "reload")

    @classmethod
    def detect(cls, paths: DesktopPaths) -> Self | None:
        path = paths.config / "hypr/hyprland.lua"
        if not path.is_file() or not shutil.which("Hyprland"):
            return None
        try:
            result = subprocess.run(["hyprctl", "-j", "version"], capture_output=True,
                                    text=True, check=True, timeout=2)
            version = json.loads(result.stdout).get("version", "")
            if not re.match(r"^0\.57\.", version):
                return None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return cls(path.resolve())

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        if edit.path.name == "hyprland.lua" and BEGIN.encode() in (edit.after or b""):
            return cls(edit.path)
        return None

    def colors(self, content: bytes | None, field: str | None = None) -> tuple[str, ...]:
        return ()

    def plan(self, field: str, color: str) -> Edit:
        raise ValueError(f"Hyprland does not support color setting {field}")

    def plan_colors(self, colors: dict[str, str]) -> Edit:
        return self.plan_appearance(colors, {})

    def plan_appearance(self, colors: dict[str, str], values: dict[str, int | float]) -> Edit:
        if colors or values.keys() - set(self.appearance_fields):
            raise ValueError("Unsupported Hyprland setting")
        read_appearance(values)
        before = self.path.read_bytes()
        if not values:
            return Edit(self.path, before, before)
        original = before.decode("utf-8")
        blocks = BLOCK.findall(original)
        if original.count(BEGIN) != len(blocks) or original.count(END) != len(blocks) or len(blocks) > 1:
            raise ValueError("Invalid SurfaceLoom block in Hyprland configuration")
        lines = [BEGIN]
        for field, key in (("window-radius", "decoration.rounding"),
                           ("window-border-width", "general.border_size")):
            if field in values:
                group, option = key.split(".")
                lines.append(f"hl.config({{ {group} = {{ {option} = {values[field]} }} }})")
        if "window-acrylic-opacity" in values:
            opacity = values["window-acrylic-opacity"]
            lines.extend((
                'hl.config({ general = { col = { active_border = "rgba(aa98cf99)", inactive_border = "rgba(85818e44)" } } })',
                'hl.config({ decoration = { blur = { enabled = true, variant = "acrylic", size = 8, passes = 2,',
                '  ignore_opacity = false, brightness = 0.72, acrylic = { refraction = 10, bulb = 28,',
                '  clarity = 0.35, aberration = 0.015, tint = "rgba(16151cc8)" } } } })',
                'hl.window_rule({ name = "surfaceloom-acrylic",',
                r'  match = { class = [[^(org\.kde\.dolphin|dolphin|com\.mitchellh\.ghostty|org\.omarchy\.surfaceloom)$]] },',
                f'  opacity = "{opacity:g} override {opacity:g} override 1 override" }})',
            ))

        if any(field in values for field in ("window-open-ms", "window-close-ms", "layer-fade-ms")):
            lines.append('hl.curve("surfaceloomEase", { type = "bezier", points = {{0.2, 0.85}, {0.25, 1}} })')
        for field, leaves, style in (
            ("window-open-ms", ("windowsIn", "fadeIn"), "popin 82%"),
            ("window-close-ms", ("windowsOut", "fadeOut"), "popin 88%"),
            ("layer-fade-ms", ("layersIn", "layersOut", "fadeLayersIn", "fadeLayersOut"), None),
        ):
            if field not in values:
                continue
            for leaf in leaves:
                duration = values[field]
                args = f'leaf = "{leaf}", enabled = {str(duration > 0).lower()}'
                if duration:
                    args += f', speed = {duration / 100:g}, bezier = "surfaceloomEase"'
                    if not leaf.startswith("fade") and (style or leaf.startswith("layers")):
                        args += f', style = "{style or "fade"}"'
                lines.append(f"hl.animation({{ {args} }})")
        lines.append(END)
        block = "\n".join(lines) + "\n"
        updated = BLOCK.sub(lambda _: block, original) if blocks else original.rstrip("\n") + "\n\n" + block
        if updated != original:
            with tempfile.TemporaryDirectory(prefix="surfaceloom-hyprland-") as directory:
                candidate = Path(directory) / "hyprland.lua"
                candidate.write_text(updated, encoding="utf-8")
                try:
                    result = subprocess.run(["Hyprland", "--verify-config", "-c", str(candidate)],
                                            capture_output=True, text=True, timeout=5)
                except subprocess.SubprocessError as error:
                    raise ValueError("Hyprland configuration check failed") from error
                if result.returncode:
                    raise ValueError(f"Hyprland rejected the preview:\n{result.stdout or result.stderr}")
        return Edit(self.path, before, updated.encode("utf-8"))
