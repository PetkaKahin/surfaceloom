import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import editor, profile, theme
from surfaceloom.adapters.omarchy import OmarchyShellAdapter
from surfaceloom.adapters.qtengine import QtEngineAdapter


class SurfaceAppearanceTest(unittest.TestCase):
    def test_reject_invalid_geometry_and_opacity(self):
        for field, value in (("popup-padding", True), ("popup-padding", 6.5),
                             ("panel-opacity", 1.1), ("popup-opacity", float("nan"))):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                profile.read_appearance({field: value})

    def test_apply_and_undo_color_padding_and_alpha_together(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "shell.toml"
            original = b'[bar]\nbackground = "#101820"\n[spacing]\nscale = 1.2\n'
            path.write_bytes(original)
            shell = OmarchyShellAdapter(path, {})
            with patch.dict("os.environ", {"XDG_STATE_HOME": str(root / "state")}):
                preview = editor.plan_theme((shell,), {"bar_background": "#334455"},
                                            {"popup-padding": 16, "panel-opacity": 0.8})
                self.assertEqual(preview.supported, 3)
                self.assertEqual(path.read_bytes(), original)
                theme.apply_theme(preview.edits, "Example")
                for line in ('background = "#334455"', 'popup-padding = 16',
                             'background-alpha = 0.8', 'scale = 1.2'):
                    self.assertIn(line, path.read_text())
                history = theme.history()
                version = history[0]["id"]
                theme.rollback_theme(version, theme.theme_rollback_plan(version, history))
                self.assertEqual(path.read_bytes(), original)

    def test_qt_does_not_substitute_window_opacity_for_panel_alpha(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "qt.colors"
            path.write_text("[Colors:Window]\nBackgroundNormal=16,32,48\n")
            preview = editor.plan_theme((QtEngineAdapter(path),), {"window_background": "#334455"},
                                        {"panel-opacity": 0.8})
            self.assertEqual(preview.supported, 1)
            self.assertIn(b"51,68,85", preview.edits[0].after)
            self.assertNotIn(b"opacity", preview.edits[0].after)
