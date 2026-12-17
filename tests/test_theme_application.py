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

    def test_restore_earlier_theme_version_includes_components_added_on_reapply(self):
        qt, shell = self.qt, self.shell
        qt_applied = b"[Colors:Selection]\nBackgroundNormal=171,205,239\n"
        shell_applied = b"[bar]\nbackground = \"#123456\"\n"
        unrelated = qt.with_name("unrelated.colors")
        theme.apply_theme((theme.Edit(qt, self.initial_qt, qt_applied),), "Iris")
        version = theme.history()[0]["id"]
        theme.apply_theme((theme.Edit(shell, None, shell_applied),), "Iris")
        theme.apply_theme((theme.Edit(unrelated, None, b"unrelated\n"),), "Ember")

        entries = theme.history()
        edits = theme.theme_rollback_plan(version, entries, before=False)
        self.assertTrue(theme.rollback_theme(version, edits, before=False))
        self.assertEqual(qt.read_bytes(), qt_applied)
        self.assertFalse(shell.exists())
        self.assertEqual(unrelated.read_bytes(), b"unrelated\n")

        theme.apply_theme((theme.Edit(shell, None, shell_applied),), "Iris")
        entries = theme.history()
        self.assertTrue(theme.rollback_theme(version, theme.theme_rollback_plan(version, entries)))
        self.assertEqual(qt.read_bytes(), self.initial_qt)
        self.assertFalse(shell.exists())

    def test_initial_restore_groups_all_history_and_accepts_already_restored_files(self):
        qt_applied = b"[Colors:Selection]\nBackgroundNormal=171,205,239\n"
        shell_applied = b"[bar]\nbackground = \"#123456\"\n"
        terminal = self.qt.with_name("ghostty.conf")
        terminal.write_bytes(b"background = #112233\n")
        theme.apply(theme.Edit(self.qt, self.initial_qt, qt_applied))
        theme.apply_theme((theme.Edit(self.shell, None, shell_applied),), "Iris")
        theme.apply_theme((theme.Edit(terminal, terminal.read_bytes(), b"background = #AABBCC\n"),), "Ember")
        terminal.write_bytes(b"background = #112233\n")

        edits = theme.initial_rollback_plan(theme.history())
        self.assertEqual({edit.path for edit in edits}, {self.qt, self.shell})
        self.assertTrue(theme.rollback_initial(edits))
        self.assertEqual(self.qt.read_bytes(), self.initial_qt)
        self.assertFalse(self.shell.exists())
        entries = theme.history()
        self.assertEqual(theme.initial_rollback_plan(entries), ())
        reset = entries[-1]["batch_id"]
        self.assertTrue(theme.rollback_theme(reset, theme.theme_rollback_plan(reset, entries)))
        self.assertEqual(self.qt.read_bytes(), qt_applied)
        self.assertEqual(self.shell.read_bytes(), shell_applied)

    def test_initial_restore_preserves_external_edits_and_rejects_stale_preview(self):
        theme.apply(theme.Edit(self.qt, self.initial_qt, b"applied\n"))
        preview = theme.initial_rollback_plan(theme.history())
        theme.apply(theme.Edit(self.shell, None, b"new override\n"))
        with self.assertRaisesRegex(ValueError, "history changed"):
            theme.rollback_initial(preview)

        preview = theme.initial_rollback_plan(theme.history())
        self.shell.write_bytes(b"manual edit\n")
        with self.assertRaisesRegex(ValueError, "changed outside SurfaceLoom"):
            theme.rollback_initial(preview)
        self.assertEqual(self.qt.read_bytes(), b"applied\n")
        self.assertEqual(self.shell.read_bytes(), b"manual edit\n")
