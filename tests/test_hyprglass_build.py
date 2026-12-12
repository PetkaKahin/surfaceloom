import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import install
from surfaceloom.adapters import hyprglass


class HyprGlassBuildTest(unittest.TestCase):
    def test_installer_bundles_the_patch_and_license(self):
        with zipfile.ZipFile(io.BytesIO(install.build_application())) as archive:
            self.assertEqual(archive.read("surfaceloom/native/hyprglass-lens.patch"), hyprglass.lens_patch())
            self.assertIn(b"Copyright", archive.read("surfaceloom/native/HyprGlass-LICENSE"))

    def test_upgrade_builds_new_cache_entry_and_keeps_external_plugins_external(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            header = root / "src/version.h"
            header.parent.mkdir()
            header.write_text(hyprglass.HYPRLAND_COMMIT)
            config = root / "hyprland.lua"
            old = root / "surfaceloom/hyprglass-1.2.0-previous.so"
            old.parent.mkdir()
            old.touch()

            def query(command, **kwargs):
                if command[0] == "hyprctl":
                    return b'[{"name":"hyprglass"}]'
                if command[1] == "--modversion":
                    return b"local ABI"
                return f"-I{root}"

            version = {"commit": hyprglass.HYPRLAND_COMMIT}
            with patch.dict("os.environ", {"XDG_CACHE_HOME": directory}), patch(
                "shutil.which", return_value="/tool"
            ), patch("subprocess.check_output", side_effect=query):
                config.write_text(f"local glassPath = {json.dumps(str(old))}")
                first = hyprglass.build_path(version, config)
                self.assertIsNotNone(first)
                self.assertNotEqual(first, old)
                with patch.object(hyprglass, "lens_patch", return_value=b"changed shader"):
                    self.assertNotEqual(first, hyprglass.build_path(version, config))
                config.write_text('-- externally managed plugin')
                self.assertIsNone(hyprglass.build_path(version, config))
