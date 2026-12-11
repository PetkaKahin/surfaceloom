import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import catalog, editor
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
                self.assertIn(b'refraction = 38, bulb = 44', edit.after)
                self.assertIn(b'surfaceloom-glass-preview', edit.after)
                self.assertNotIn(b'dolphin', edit.after)
                self.assertEqual(path.read_bytes(), edit.before)
                path.write_bytes(edit.after)
                self.assertFalse(editor.plan_theme((adapter, qt), item.colors, item.appearance).changed)
                self.assertEqual(path.read_text().count(BEGIN), 1)
                verify.assert_called_once()
