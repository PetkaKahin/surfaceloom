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
from . import hyprglass
from .base import DesktopPaths

BEGIN = "-- BEGIN SurfaceLoom"
END = "-- END SurfaceLoom"
BLOCK = re.compile(r"(?ms)^" + BEGIN + r"\n.*?^" + END + r"\n?")


@dataclass(frozen=True)
class HyprlandAdapter:
    path: Path
    plugin_path: Path | None = None

    label: ClassVar[str] = "window_motion"
    fields: ClassVar[tuple[str, ...]] = ()
    appearance_fields: ClassVar[tuple[str, ...]] = (
        "window-radius", "window-border-width", "window-acrylic-opacity", "glass-secondary-opacity", "window-open-ms", "window-close-ms", "layer-fade-ms",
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
            version = json.loads(result.stdout)
            if not re.match(r"^0\.57\.", version.get("version", "")):
                return None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return cls(path.resolve(), hyprglass.build_path(version, path))

    @classmethod
    def for_snapshot(cls, edit: Edit) -> Self | None:
        if edit.path.name == "hyprland.lua" and BEGIN.encode() in (edit.after or b""):
            return cls(edit.path)
        return None

    def saved_glass_opacity(self, *, secondary: bool = False) -> float | None:
        block = BLOCK.search(self.path.read_text(encoding="utf-8"))
        if block:
            pattern = r" = (0(?:\.\d+)?|1)$"
            if secondary:
                setting = re.search(r"^-- glass-secondary-opacity" + pattern, block[0], re.M)
                if setting:
                    return float(setting[1])
            setting = re.search(r"^-- glass-background-opacity" + pattern, block[0], re.M)
            if setting:
                return float(setting[1])
        return None

    def verify_active(self, appearance: dict[str, int | float]) -> bool:
        try:
            errors = subprocess.check_output(["hyprctl", "configerrors"], text=True, timeout=3)
            if errors.strip():
                return False
            for field, option in (("window-border-width", "general:border_size"),
                                  ("window-radius", "decoration:rounding")):
                if field in appearance:
                    result = subprocess.check_output(["hyprctl", "-j", "getoption", option], timeout=3)
                    if json.loads(result).get("int") != appearance[field]:
                        return False
            if "window-acrylic-opacity" in appearance and self.plugin_path and self.plugin_path.is_file():
                result = subprocess.check_output(["hyprctl", "-j", "hyprglass", "status"], timeout=3)
                status = json.loads(result)
                return (status.get("version") == hyprglass.BUILD_VERSION and status.get("active") is True
                        and status.get("shaders") in ("pending", "ready"))
            return True
        except (OSError, ValueError, subprocess.SubprocessError):
            return False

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
        if "window-radius" in values:
            lines.append('hl.window_rule({ name = "surfaceloom-app-corners", '
                         'match = { class = ".+", fullscreen = false }, '
                         f'rounding = {values["window-radius"]} }})')
        if "window-acrylic-opacity" in values:
            opacity = values["window-acrylic-opacity"]
            secondary = values.get("glass-secondary-opacity", opacity)
            mask = max(0.001, min(0.32, secondary / 2))
            lines.extend((f"-- glass-background-opacity = {opacity:g}", f"-- glass-secondary-opacity = {secondary:g}"))

            if self.plugin_path:
                path_literal = json.dumps(str(self.plugin_path), ensure_ascii=False)
                lines.extend((
                    f'local glassPath = {path_literal}',
                    'if hl.version() == "0.57.2" then',
                    '  local cached = io.open(glassPath, "rb")',
                    '  if cached then cached:close() hl.plugin.load(glassPath) end',
                    'end',
                ))
            threshold = format(mask, "g")
            lines.extend((
                'local focus = "rgba(8c829267)"',
                'local idle = "rgba(59565d45)"',
                'hl.config({ general = { col = { active_border = focus, inactive_border = idle } },',
                '  group = { col = { border_active = focus, border_inactive = idle } },',
                '  decoration = { shadow = { color = "rgba(00000050)" }, blur = {',
                '    enabled = true, variant = "acrylic", size = 8, passes = 3, popups = true,',
                '    ignore_opacity = true, xray = false, brightness = 0.94, acrylic = { refraction = 38, bulb = 32,',
                '    clarity = 0.025, aberration = 0.018, tint = "rgba(16171c38)" } } } })',
                'local menus = { "omarchy-menu", "omarchy-clipboard", "omarchy-emojis", "omarchy-bar", "omarchy-dock",'
                '  "omarchy-keyboard-panel", "omarchy-network-qr", "omarchy-dock-apps", "omarchy-image-selector" }',
                'for _, ns in ipairs(menus) do',
                '  hl.layer_rule({ name = "surfaceloom-" .. ns, match = { namespace = "^" .. ns .. "$" },',
                f'    blur = true, blur_popups = true, ignore_alpha = {mask:g}, xray = false }})',
                'end',
                'local hg = hl.plugin.hyprglass',
                'if hg and hg.preset and hg.layer then',
                '  hg.preset("surfaceloom", { blur_strength = 0.85, blur_iterations = 2,',
                '    brightness = 1.18, adaptive_dim = 0.06, contrast = 1.0, saturation = 1.0,',
                '    edge_height = 0, edge_thickness_px = 36, refraction_strength = 0.70, refraction_spread = 0,',
                f'    bevel_strength = {1-opacity:.4f}, bevel_size = 1.0, bevel_angle = 315, bevel_shadow = 0.25,',
                '    bevel_tint = 0.75, fresnel_tint = 1.0, focus_light = 0, specular_angle = 315,',
                f'    fresnel_strength = {1-opacity:.4f}, specular_strength = {1.5*(1-opacity):.4f},',
                '    chromatic_aberration = 0.08, tint_color = 0x16171c38 })',
                '  hg.preset("surfaceloom-menu", { inherits = "surfaceloom", blur_strength = 0.95,',
                f'    bevel_strength = {1-secondary:.4f}, fresnel_strength = {1-secondary:.4f},',
                f'    specular_strength = {1.5*(1-secondary):.4f}, edge_thickness_px = 24, refraction_strength = 0.52 }})',
                '  hl.window_rule({ name = "surfaceloom-terminal-glass",',
                r'    match = { class = [[^(com\.mitchellh\.ghostty|org\.surfaceloom\.Glass|kitty|Alacritty|foot)$]] },',
                '    tag = "+hyprglass_preset_surfaceloom" })',
                '  hg.config({ windows = { live_resample_fps = 0 }, layers = { enabled = true, live_resample_fps = 0,'
                '    popups = { enabled = true, preset = "surfaceloom-menu",'
                '    mask_mode = "contour", mask_threshold = ' + threshold + ' } } })',
                '  for _, ns in ipairs(menus) do',
                '    hg.layer(ns, { preset = "surfaceloom-menu", mask_mode = "contour", mask_threshold = ' + threshold + ' })',
                '  end',
                'end',
                'hl.window_rule({ name = "surfaceloom-ghostty-alpha",',
                r'  match = { class = [[^com\.mitchellh\.ghostty$]] }, opacity = "1 override 1 override 1 override" })',
                'hl.window_rule({ name = "surfaceloom-glass-preview", match = { class = [[^org\\.surfaceloom\\.Glass$]] },',
                '  float = true, center = true, size = {"monitor_w * 0.68", "monitor_h * 0.52"},',
                '  no_blur = false, opacity = "1 override 1 override 1 override" })',
            ))

        if any(field in values for field in ("window-open-ms", "window-close-ms", "layer-fade-ms")):
            lines.extend((
                'hl.curve("surfaceloomOpen", { type = "bezier", points = {{0.25, 0.65}, {0.32, 1}} })',
                'hl.curve("surfaceloomClose", { type = "bezier", points = {{0.4, 0}, {0.85, 0.6}} })',
            ))
        if values.get("layer-fade-ms", 0) > 0:
            lines.append('hl.layer_rule({ name = "surfaceloom-menu-motion", '
                         'match = { namespace = "^(omarchy-menu|omarchy-emojis|omarchy-clipboard|omarchy-keyboard-panel|omarchy-dock-apps|omarchy-image-selector)$" }, '
                         'no_anim = false, animation = "popin 88%" })')
        for field, leaf, curve, style in (
            ("window-open-ms", "windowsIn", "Open", "gnomed"),
            ("window-open-ms", "fadeIn", "Open", None),
            ("window-open-ms", "windowsMove", "Open", None),
            ("window-open-ms", "workspaces", "Open", "slidefade 15%"),
            ("window-open-ms", "border", "Open", None),
            ("window-close-ms", "windowsOut", "Close", "gnomed"),
            ("window-close-ms", "fadeOut", "Close", None),
            ("layer-fade-ms", "layersIn", "Open", "popin 88%"),
            ("layer-fade-ms", "layersOut", "Close", "popin 93%"),
            ("layer-fade-ms", "fadeLayersIn", "Open", None),
            ("layer-fade-ms", "fadeLayersOut", "Close", None),
            ("layer-fade-ms", "fadePopupsIn", "Open", None),
            ("layer-fade-ms", "fadePopupsOut", "Close", None),
        ):
            if field not in values:
                continue
            duration = values[field]
            args = f'leaf = "{leaf}", enabled = {str(duration > 0).lower()}'
            if duration:
                args += f', speed = {duration / 100:g}'
                args += f', bezier = "surfaceloom{curve}"'
                if style:
                    args += f', style = "{style}"'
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
