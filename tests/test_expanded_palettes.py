import tempfile
import unittest
from pathlib import Path

from surfaceloom import catalog, editor
from surfaceloom.adapters.base import DesktopPaths
from surfaceloom.adapters.ghostty import GhosttyAdapter
from surfaceloom.adapters.qtengine import QtEngineAdapter


class ExpandedPaletteTest(unittest.TestCase):
    def test_qt_styles_multiple_groups_and_preserves_comments_and_alpha(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "qt.colors"
            path.write_bytes(b"# scheme\r\n[Colors:View]\r\nBackgroundNormal=12,34,56,200\r\n"
                             b"[Colors:View][Inactive]\r\nBackgroundNormal=99,99,99\r\n"
                             b"[General]\r\nName=Existing\r\n")
            adapter = QtEngineAdapter.from_scheme(path)
            edit = adapter.plan_colors({"view_background": "#102030", "button_text": "#F0F1F2"})
            self.assertIn(b"BackgroundNormal=16,32,48,200\r\n", edit.after)
            self.assertIn(b"[Colors:View][Inactive]\r\nBackgroundNormal=16,32,48\r\n", edit.after)
            self.assertIn(b"[Colors:Button]\r\nForegroundNormal=240,241,242\r\n", edit.after)
            self.assertIn(b"[General]\r\nName=Existing\r\n", edit.after)
            self.assertEqual(adapter.colors(edit.after, "view_background"), ("#102030",))

    def test_ghostty_edits_the_active_include_and_preserves_non_color_options(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / ".config/ghostty/config"
            config.parent.mkdir(parents=True)
            active = home / ".local/state/omarchy/current/theme/ghostty.conf"
            active.parent.mkdir(parents=True)
            active.write_text("background = #112233\nbackground-opacity = 0.9\npalette = 1=#AA0000\n")
            config.write_text('config-file = ?"~/.local/state/omarchy/current/theme/ghostty.conf"\n')
            target = GhosttyAdapter.detect(DesktopPaths(home, config.parent.parent))
            self.assertIsNotNone(target)
            pine = next(item for item in catalog.themes() if item.name == "Pine")
            preview = editor.plan_theme((target,), pine.colors)
            self.assertEqual(preview.supported, 5)
            self.assertIn(b"background = #112E27\n", preview.edits[0].after)
            self.assertIn(b"background-opacity = 0.9\npalette = 1=#AA0000\n", preview.edits[0].after)
            self.assertTrue(active.read_text().startswith("background = #112233"))
            config.write_text(config.read_text() + "config-file = override.conf\n")
            self.assertIsNone(GhosttyAdapter.detect(DesktopPaths(home, config.parent.parent)))
