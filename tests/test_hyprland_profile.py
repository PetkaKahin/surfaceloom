import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import catalog, editor, theme
from surfaceloom.adapters.ghostty import GhosttyAdapter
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
                self.assertIn(b'variant = "acrylic"', edit.after)
                self.assertIn(b'popin 82%', edit.after)
                self.assertIn(b'spring = "surfaceloomSpring"', edit.after)
                self.assertIn(b'bevel_angle = 315', edit.after)
                self.assertIn(b'popups = { enabled = true, preset = "surfaceloom-menu"', edit.after)
                self.assertIn(b'refraction = 38, bulb = 32', edit.after)
                self.assertIn(b'surfaceloom-glass-preview', edit.after)
                self.assertNotIn(b'dolphin', edit.after)
                self.assertEqual(path.read_bytes(), edit.before)
                path.write_bytes(edit.after)
                self.assertFalse(editor.plan_theme((adapter, qt), item.colors, item.appearance).changed)
                self.assertEqual(path.read_text().count(BEGIN), 1)
                verify.assert_called_once()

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
                self.assertIn("scrim-alpha = 0.16", shell.path.read_text())
                self.assertIn("ignore_alpha = 0.32", compositor.path.read_text())
                self.assertFalse(editor.plan_catalog_theme(targets, item).changed)
                history = theme.history()
                batch = history[0]["batch_id"]
                theme.rollback_theme(batch, theme.theme_rollback_plan(batch, history))
                self.assertEqual([theme.read_scheme(a.path) for a in targets], originals)
