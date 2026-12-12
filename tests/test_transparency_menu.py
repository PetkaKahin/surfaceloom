import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from surfaceloom import catalog
from surfaceloom.adapters.hyprland import HyprlandAdapter
from surfaceloom.menu import Menu


class TransparencyMenuTest(unittest.TestCase):
    def test_select_apply_reopen_and_cancel(self):
        item, = catalog.themes()
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            compositor = HyprlandAdapter(root / "hyprland.lua")
            compositor.path.write_text("-- BEGIN SurfaceLoom\n-- glass-background-opacity = 0.7\n-- END SurfaceLoom\n")
            menu = Mock()
            menu.text.side_effect = lambda key: key
            menu.translations.active_language.return_value = "ru"
            # Start from a legacy shared value. Save transparency and blur independently, then cancel another edit.
            menu.choose.side_effect = [0, 1, 12, 2, 20, 3, 14, 0, 0, 2, 9, 3, 2, 4, None]
            with (patch.dict(os.environ, XDG_STATE_HOME=str(root / "state")),
                  patch("surfaceloom.menu.adapters.discover", return_value=(compositor,)),
                  patch("surfaceloom.adapters.hyprland.subprocess.run") as verify,
                  patch("surfaceloom.menu.editor.refresh", return_value=()),
                  patch.object(HyprlandAdapter, "verify_active", return_value=True)):
                verify.return_value.returncode = 0
                Menu.theme_catalog(menu)
            self.assertEqual(compositor.saved_glass_opacity(), 0.4)
            self.assertEqual(compositor.saved_glass_opacity(secondary=True), 0)
            self.assertEqual(compositor.saved_glass_blur(), 70)
            self.assertIn("ignore_alpha = 0.001", compositor.path.read_text())
            picker_calls = [c for c in menu.choose.call_args_list if c.args[0] == "glass_choose_transparency"]
            self.assertEqual([c.kwargs["selected"] for c in picker_calls], [6, 6, 20])
            blur_calls = [c for c in menu.choose.call_args_list if c.args[0] == "glass_choose_blur"]
            self.assertEqual([c.kwargs["selected"] for c in blur_calls], [3, 14])
