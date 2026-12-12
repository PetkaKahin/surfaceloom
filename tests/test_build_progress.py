from pathlib import Path
from threading import Event, get_ident
import unittest
from unittest.mock import Mock, patch

from surfaceloom.menu import Menu


class BuildProgressTest(unittest.TestCase):
    def test_ui_keeps_drawing_while_compiler_is_busy_and_propagates_failure(self):
        menu = Mock()
        menu.text.side_effect = lambda key: key
        frames = []
        rendered = Event()
        ui_thread = get_ident()

        def draw(row, column, message):
            self.assertEqual(get_ident(), ui_thread)
            if "glass_compile" in message:
                frames.append(message)
                if len(frames) == 2:
                    rendered.set()

        def build(path, report):
            report("glass_compile")
            if not rendered.wait(timeout=3):
                raise AssertionError("UI did not redraw during compilation")
            raise OSError("compiler failed")

        menu.view.put.side_effect = draw
        with patch("surfaceloom.menu.hyprglass.prepare", side_effect=build):
            with self.assertRaisesRegex(OSError, "compiler failed"):
                Menu.prepare_glass(menu, Path("plugin.so"))
        self.assertNotEqual(frames[0], frames[1])
