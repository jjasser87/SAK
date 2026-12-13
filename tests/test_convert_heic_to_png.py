import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pillow_heif import register_heif_opener

from converters.convert_heic_to_png import convert_heic_to_png, convert_heics_in_directory

register_heif_opener()

SCRIPT = Path(__file__).resolve().parents[1] / "converters/convert_heic_to_png.py"


class ConvertHeicToPngTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)

    def make_heic(self, name, size=(32, 48), mode="RGB", color=(200, 30, 30), **kwargs):
        path = self.folder / name
        with Image.new(mode, size, color) as image:
            image.save(path, "HEIF", quality=100, **kwargs)
        return path

    def test_converts_beside_source_and_preserves_size_and_color(self):
        source = self.make_heic("photo.heic")
        output = convert_heic_to_png(source)
        self.assertEqual(output, source.with_suffix(".png").absolute())
        with Image.open(output) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (32, 48))
            red, green, blue = image.convert("RGB").getpixel((16, 24))
            self.assertGreater(red, 150)
            self.assertLess(green, 80)
            self.assertLess(blue, 80)

    def test_uppercase_heif_extension_and_custom_output(self):
        source = self.make_heic("Photo.HEIF")
        output = convert_heic_to_png(source, self.folder / "custom name.png")
        self.assertEqual(output.name, "custom name.png")
        with Image.open(output) as image:
            self.assertEqual(image.format, "PNG")

    def test_transparency_is_preserved(self):
        source = self.make_heic("alpha.heic", mode="RGBA", color=(0, 0, 0, 0))
        output = convert_heic_to_png(source)
        with Image.open(output) as image:
            self.assertIn("A", image.getbands())
            self.assertEqual(image.convert("RGBA").getpixel((0, 0))[3], 0)

    def test_existing_output_requires_overwrite(self):
        source = self.make_heic("photo.heic")
        output = convert_heic_to_png(source)
        original = output.read_bytes()
        with self.assertRaises(FileExistsError):
            convert_heic_to_png(source)
        self.assertEqual(output.read_bytes(), original)
        output.write_bytes(b"stale")
        convert_heic_to_png(source, overwrite=True)
        with Image.open(output) as image:
            self.assertEqual(image.format, "PNG")

    def test_invalid_inputs_leave_no_files_behind(self):
        with self.assertRaisesRegex(ValueError, "Not a HEIC/HEIF"):
            convert_heic_to_png(self.folder / "photo.jpg")
        with self.assertRaisesRegex(ValueError, "Not a file"):
            convert_heic_to_png(self.folder / "missing.heic")
        corrupt = self.folder / "corrupt.heic"
        corrupt.write_bytes(b"not a real image")
        with self.assertRaisesRegex(ValueError, "corrupt.heic"):
            convert_heic_to_png(corrupt)
        source = self.make_heic("photo.heic")
        with self.assertRaisesRegex(ValueError, "must end in .png"):
            convert_heic_to_png(source, self.folder / "photo.jpg")
        self.assertEqual(list(self.folder.glob("*.png")), [])
        self.assertEqual(list(self.folder.glob(".*")), [])

    def test_directory_converts_all_heic_files_and_reports_failures(self):
        self.make_heic("a.heic")
        self.make_heic("b.HEIF")
        (self.folder / "broken.heic").write_bytes(b"nope")
        (self.folder / "notes.txt").write_text("ignored")
        converted, failed = convert_heics_in_directory(self.folder)
        self.assertEqual((converted, failed), (2, 1))
        self.assertEqual(
            sorted(p.name for p in self.folder.glob("*.png")), ["a.png", "b.png"]
        )

    def test_empty_directory(self):
        self.assertEqual(convert_heics_in_directory(self.folder), (0, 0))

    def test_cli_file_directory_and_error_exit(self):
        source = self.make_heic("photo.heic")
        command = [sys.executable, str(SCRIPT), str(source)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.folder / "photo.png").is_file())

        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)

        result = subprocess.run(
            command + ["--overwrite", "-o", str(self.folder / "other.png")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.folder / "other.png").is_file())

        self.make_heic("second.heic")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.folder)], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stdout)
        self.assertTrue((self.folder / "second.png").is_file())

        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.folder), "-o", "x.png"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("single file", result.stderr)

        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.folder / "missing")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a valid", result.stderr)


if __name__ == "__main__":
    unittest.main()
