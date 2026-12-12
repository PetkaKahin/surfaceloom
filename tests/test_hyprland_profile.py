import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import catalog, editor, theme
from surfaceloom.adapters.ghostty import GhosttyAdapter
from surfaceloom.adapters.hyprglass import BUILD_VERSION
from surfaceloom.adapters.omarchy import OmarchyShellAdapter
from surfaceloom.adapters.hyprland import BEGIN, HyprlandAdapter
from surfaceloom.adapters.qtengine import QtEngineAdapter


class HyprlandProfileTest(unittest.TestCase):
    def test_acrylic_profile_only_edits_hyprland_and_can_be_reapplied(self):
        item, = catalog.themes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "hyprland.lua"
            path.write_text("-- existing config\n")
            adapter = HyprlandAdapter(path)
            qt = QtEngineAdapter(root / "qt.colors")
            with patch("surfaceloom.adapters.hyprland.subprocess.run") as verify:
                verify.return_value.returncode = 0
                plan = editor.plan_theme((adapter, qt), item.colors, item.appearance)
                edit, = plan.edits
                self.assertEqual(edit.path, path)
                self.assertIn(b'variant = "kawase"', edit.after)
                self.assertIn(b'style = "gnomed"', edit.after)
                self.assertNotIn(b'spring =', edit.after)
                self.assertIn(b'bevel_strength = 0, specular_strength = 0', edit.after)
                self.assertIn(b'popups = { enabled = true, preset = "surfaceloom-menu"', edit.after)
                self.assertIn(b'windows = { live_resample_fps = 0 }', edit.after)
                self.assertIn(b'layers = { enabled = true, live_resample_fps = 0', edit.after)
                self.assertNotIn(b'force_live_resample', edit.after)
                self.assertNotIn(b'bulb =', edit.after)
                self.assertIn(b'surfaceloom-glass-preview', edit.after)
                self.assertNotIn(b'dolphin', edit.after)
                self.assertEqual(path.read_bytes(), edit.before)
                path.write_bytes(edit.after)
                self.assertFalse(editor.plan_theme((adapter, qt), item.colors, item.appearance).changed)
                self.assertEqual(path.read_text().count(BEGIN), 1)
                verify.assert_called_once()

    def test_managed_glass_reload_checks_the_active_renderer(self):
        with tempfile.TemporaryDirectory() as directory:
            plugin = Path(directory) / "hyprglass.so"
            plugin.touch()
            compositor = HyprlandAdapter(Path(directory) / "hyprland.lua", plugin)
            for version, shaders, active, expected in (
                ("1.2.0-sl3", "ready", True, False), (BUILD_VERSION, "failed", True, False),
                (BUILD_VERSION, "pending", True, True), (BUILD_VERSION, "ready", True, True),
                (BUILD_VERSION, "ready", False, False),
            ):
                status = json.dumps(dict(version=version, shaders=shaders, active=active))
                with self.subTest(version=version, shaders=shaders, active=active), patch(
                    "subprocess.check_output", side_effect=["", status]
                ):
                    self.assertEqual(compositor.verify_active({"window-acrylic-opacity": 0.75}), expected)

    def test_depth_glass_presets_preserve_external_plugin_and_native_fallback(self):
        item, = catalog.themes()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hyprland.lua"
            path.write_text("-- existing config\n")
            opacity = {"window-acrylic-opacity": item.appearance["window-acrylic-opacity"]}
            with patch("surfaceloom.adapters.hyprland.subprocess.run") as verify:
                verify.return_value.returncode = 0
                native = HyprlandAdapter(path).plan_appearance({}, opacity).after
                private = HyprlandAdapter(path, path.parent / "hyprglass.so").plan_appearance({}, opacity).after
                disabled = HyprlandAdapter(path).plan_appearance({}, {**opacity, "glass-blur": 0}).after
            self.assertIn(b"hl.plugin.load(glassPath)", private)
            for config in (private, native):
                self.assertNotIn(b"edge_thickness_px", config)
                self.assertNotIn(b"blur_iterations", config)
                self.assertIn(b'fresnel_reflection = 0', config)
                self.assertIn(b'variant = "kawase", size = 4, passes = 2', config)
                self.assertIn(b'hg.preset("surfaceloom-menu", { inherits = "surfaceloom", xray = true })', config)
                self.assertIn(b'"omarchy-dock"', config)
                self.assertIn(b'blur_popups = true, ignore_alpha = 0.32, xray = true', config)
                self.assertIn(b'mask_mode = "contour"', config)
                self.assertIn(b'blur_strength = 0.15', config)
            self.assertIn(b'-- glass-blur = 0', disabled)
            self.assertIn(b'blur_strength = 0,', disabled)
            self.assertIn(b'enabled = false, variant = "kawase"', disabled)

    def test_native_client_blur_and_menu_mask_restore_together(self):
        item, = catalog.themes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            compositor = HyprlandAdapter(root / "hyprland.lua")
            ghostty = GhosttyAdapter(root / "ghostty.conf")
            shell = OmarchyShellAdapter(root / "shell.toml", {("menu", "background"): "#222222",
                                                               ("popups", "background"): "#222222"})
            compositor.path.write_bytes(b"-- personal bindings\n")
            ghostty.path.write_bytes(b"background-opacity = 1\nfont-size = 13\n")
            targets = (compositor, ghostty, shell)
            originals = [theme.read_scheme(a.path) for a in targets]
            self.assertFalse(editor.plan_catalog_theme((ghostty, shell), item).supported)
            with patch.dict("os.environ", {"XDG_STATE_HOME": str(root / "state")}), patch(
                "surfaceloom.adapters.hyprland.subprocess.run"
            ) as verify:
                verify.return_value.returncode = 0
                plan = editor.plan_catalog_theme(targets, item)
                theme.apply_theme(plan.edits, item.name)
                self.assertIn("background-opacity = 0.75", ghostty.path.read_text())
                self.assertIn("background-blur = true", ghostty.path.read_text())
                self.assertEqual(compositor.saved_glass_opacity(), 0.75)
                self.assertIn("scrim-alpha = 0.13", shell.path.read_text())
                self.assertIn("ignore_alpha = 0.275", compositor.path.read_text())
                self.assertFalse(editor.plan_catalog_theme(targets, item).changed)
                history = theme.history()
                batch = history[0]["batch_id"]
                theme.rollback_theme(batch, theme.theme_rollback_plan(batch, history))
                self.assertEqual([theme.read_scheme(a.path) for a in targets], originals)
