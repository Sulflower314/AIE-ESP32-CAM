from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from tools.flash import ARCHIVE, imported_firmware_level


class ImportedFirmwareTests(unittest.TestCase):
    def test_relocated_legacy_app(self):
        with TemporaryDirectory() as folder:
            package = Path(folder) / "import"
            shutil.copytree(ARCHIVE.parent, package)
            self.assertEqual(imported_firmware_level(package / "flash_args"), 3)

    def test_same_filename_with_different_contents(self):
        with TemporaryDirectory() as folder:
            package = Path(folder) / "import"
            shutil.copytree(ARCHIVE.parent, package)
            with (package / "camera_stream.bin").open("ab") as image:
                image.write(b"different build")
            self.assertIsNone(imported_firmware_level(package / "flash_args"))
