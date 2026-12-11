import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import editor, theme
from surfaceloom.adapters.omarchy import OmarchyShellAdapter
from surfaceloom.adapters.qtengine import QtEngineAdapter


class ThemeApplicationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name)
        env = patch.dict("os.environ", {"XDG_STATE_HOME": str(home / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.shell = home / "shell.toml"
        self.qt = home / "scheme.colors"
        self.initial_qt = b"[Colors:Selection]\nBackgroundNormal=16,32,48\n"
        self.qt.write_bytes(self.initial_qt)
        self.adapters = (
            OmarchyShellAdapter(self.shell, {
                ("bar", "background"): "#102030",
                ("bar", "text"): "#DFDFDF",
                ("popups", "background"): "#102030",
                ("notifications", "background"): "#102030",
            }),
            QtEngineAdapter(self.qt),
        )
        self.colors = {
            "bar_background": "#123456",
            "bar_text": "#EFEFEF",
            "selection_color": "#ABCDEF",
        }

    def test_apply_and_undo_both_components_as_one_theme(self):
        preview = editor.plan_theme(self.adapters, self.colors)
        self.assertEqual(preview.supported, 3)
        self.assertEqual(len(preview.edits), 2)
        self.assertFalse(self.shell.exists())
        self.assertTrue(theme.apply_theme(preview.edits, "Iris"))
        self.assertIn(b'background = "#123456"', self.shell.read_bytes())
        self.assertIn(b'text = "#EFEFEF"', self.shell.read_bytes())
        self.assertIn(b"171,205,239", self.qt.read_bytes())

        entries = theme.history()
        version = entries[0]["id"]
        self.assertEqual({row["batch_id"] for row in entries}, {version})
        self.assertEqual({row["theme_name"] for row in entries}, {"Iris"})
        self.assertTrue(theme.rollback_theme(version, theme.theme_rollback_plan(version, entries)))
        self.assertFalse(self.shell.exists())
        self.assertEqual(self.qt.read_bytes(), self.initial_qt)

    def test_failed_or_interrupted_second_write_restores_first_file(self):
        preview = editor.plan_theme(self.adapters, self.colors)
        original_write = theme.replace_scheme
        for error in (OSError, KeyboardInterrupt):
            with self.subTest(error=error):
                def fail_second(path, expected, content):
                    if path == self.qt:
                        raise error
                    original_write(path, expected, content)

                with patch.object(theme, "replace_scheme", side_effect=fail_second):
                    with self.assertRaises(error):
                        theme.apply_theme(preview.edits, "Iris")
                self.assertEqual(theme.history(), ())
                self.assertFalse(self.shell.exists())
                self.assertEqual(self.qt.read_bytes(), self.initial_qt)
