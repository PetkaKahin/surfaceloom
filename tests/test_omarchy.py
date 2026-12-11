import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from surfaceloom import theme
from surfaceloom.adapters.base import DesktopPaths
from surfaceloom.adapters.omarchy import OmarchyShellAdapter, theme_path


class ShellColorsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name)
        self.state = home / "state"
        patcher = patch.dict("os.environ", {"XDG_STATE_HOME": str(self.state)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.conf = home / ".config/omarchy/shell.toml"
        self.conf.parent.mkdir(parents=True)
        layer = theme_path(home)
        layer.mkdir(parents=True)
        (layer / "colors.toml").write_text('foreground = "#FFFFFF"\nbackground = "#101820"\n')
        (layer / "shell.toml").write_text('[bar]\nbackground = "#223344"\n')
        self.adapter = OmarchyShellAdapter.detect(DesktopPaths(home, home / ".config"))
        self.assertIsNotNone(self.adapter)

    def test_modify_existing_override_without_touching_other_lines(self):
        original = b'# comment\r\n[bar] # panel\r\nbackground=\'#223344\'  # color\r\nbackground-alpha = 0.62\r\n'
        self.conf.write_bytes(original)
        edit = self.adapter.plan("bar_background", "#124578")
        expected = original.replace(b"'#223344'", b'"#124578"')
        self.assertEqual(edit.after, expected)
        self.assertEqual(self.conf.read_bytes(), original)
        theme.apply(edit)
        self.assertEqual(self.conf.read_bytes(), expected)
        theme.rollback()
        self.assertEqual(self.conf.read_bytes(), original)

    def test_create_and_restore_missing_override(self):
        edit = self.adapter.plan("popup_background", "#778899")
        self.assertEqual(self.adapter.colors(edit.before, "popup_background"), ("#101820",))
        self.assertFalse(self.conf.exists())
        theme.apply(edit)
        self.assertEqual(self.conf.read_text(), '[popups]\nbackground = "#778899"\n')
        with self.assertRaisesRegex(ValueError, "changed"):
            self.conf.write_text("# external edit\n")
            theme.rollback(1, before=True)
        self.assertEqual(self.conf.read_text(), "# external edit\n")
        self.conf.write_bytes(edit.after)
        theme.rollback(1, before=True)
        self.assertFalse(self.conf.exists())
        theme.rollback()
        self.assertEqual(self.conf.read_bytes(), edit.after)

    def test_recover_after_creating_override_and_interrupted_commit(self):
        edit = self.adapter.plan("bar_text", "#123456")
        original_replace = theme.replace_scheme

        def interrupt_after_write(*args):
            original_replace(*args)
            raise InterruptedError

        with patch.object(theme, "replace_scheme", side_effect=interrupt_after_write):
            with self.assertRaises(InterruptedError):
                theme.apply(edit)
        self.assertEqual(theme.snapshot(theme.history()[0]), edit)
        theme.rollback(1, before=True)
        self.assertFalse(self.conf.exists())

    def test_open_v1_history_and_preserve_empty_snapshots(self):
        directory = self.state / "surfaceloom"
        directory.mkdir(parents=True)
        with sqlite3.connect(directory / "history.sqlite3") as database:
            theme.import_legacy_journal(database, directory / "journal.json")
            database.execute(theme.INSERT_CHANGE, {
                "id": 1, "action": "apply", "at": None, "path": str(self.conf),
                "before": b"", "after": b"[bar]\n", "diff": "", "target": None, "pending": 0,
            })
        self.conf.write_bytes(b"[bar]\n")
        theme.rollback(1, before=True)
        self.assertTrue(self.conf.exists())
        self.assertEqual(self.conf.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
