import tempfile
import unittest
from pathlib import Path

from surfaceloom import adapters, editor
from surfaceloom.adapters.base import DesktopPaths
from surfaceloom.adapters.qtengine import QtEngineAdapter


class AdapterRegistryTest(unittest.TestCase):
    def test_an_invalid_qt_configuration_does_not_hide_omarchy(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / ".config"
            (config / "qtengine").mkdir(parents=True)
            (config / "qtengine/config.json").write_text("invalid JSON")
            (config / "omarchy").mkdir()
            layer = home / ".local/state/omarchy/current/theme"
            layer.mkdir(parents=True)
            (layer / "shell.toml").write_text('[bar]\nbackground = "#101820"\n')

            targets = adapters.discover(DesktopPaths(home, config))
            self.assertEqual(len(targets), 1)
            preview = editor.plan_color(targets[0], "bar_background", "#345678")
            self.assertEqual(preview.before, ("#101820",))
            self.assertEqual(preview.after, ("#345678",))
            self.assertFalse(targets[0].path.exists())

    def test_history_can_recognize_an_explicit_qt_scheme(self):
        with tempfile.TemporaryDirectory() as directory:
            scheme = Path(directory) / "custom.palette"
            original = b"[Colors:Selection]\nBackgroundNormal=16,32,48\n"
            scheme.write_bytes(original)

            adapter = adapters.for_field("selection_color", scheme=scheme)
            preview = editor.plan_color(adapter, "selection_color", "#456789")
            historical_adapter = adapters.for_snapshot(preview.edit, {})
            self.assertIsInstance(historical_adapter, QtEngineAdapter)
            self.assertEqual(historical_adapter.colors(preview.edit.after), ("#456789",))
            self.assertEqual(scheme.read_bytes(), original)
