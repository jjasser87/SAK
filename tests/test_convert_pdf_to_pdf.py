import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
import pymupdf

from converters.convert_pdf_to_pdf import check_pdf_spreads, convert_pdf_to_pdf


class PdfComicTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.source = self.folder / "comic.pdf"

    def make_pdf(self, sizes=((120, 180), (120, 180))):
        with pymupdf.open() as book:
            for number, (width, height) in enumerate(sizes):
                page = book.new_page(width=width, height=height)
                page.draw_rect(page.rect, color=None, fill=(1, 0, 0) if number % 2 == 0 else (0, 0, 1))
                page.insert_text((10, 20), f"Page {number + 1}", fontsize=10)
            book.set_metadata({"title": "Comic title", "author": "Artist"})
            book.set_toc([[1, f"Chapter {i+1}", i+1] for i in range(len(sizes))])
            book.save(self.source)

    def test_layout_searchable_text_metadata_and_source_unchanged(self):
        self.make_pdf(((240, 120), (120, 180), (120, 120)))
        before = self.source.read_bytes()
        output, count = convert_pdf_to_pdf(self.source, spreads="")
        self.assertEqual(output.name, "comic-converted.pdf")
        self.assertEqual(count, 3)
        self.assertEqual(self.source.read_bytes(), before)
        with pymupdf.open(output) as book:
            self.assertEqual([(p.rect.width, p.rect.height) for p in book],
                             [(120, 240), (120, 180), (120, 120)])
            self.assertIn("Page 1", book[0].get_text())
            self.assertEqual(book.metadata["title"], "Comic title")
            pix = book[0].get_pixmap()
            self.assertEqual(pix.pixel(60, 20), (255, 255, 255))
            self.assertEqual(pix.pixel(60, 120), (255, 0, 0))
            self.assertEqual(len(book[0].get_images()), 0)

    def test_manual_spreads_both_directions_and_bookmark_remap(self):
        self.make_pdf(((120, 180), (240, 360), (120, 180)))
        for direction in ("ltr", "rtl"):
            output, count = convert_pdf_to_pdf(self.source, spreads="1-2", overwrite=True,
                                               reading_direction=direction)
            self.assertEqual(count, 2)
            with pymupdf.open(output) as book:
                self.assertEqual([row[2] for row in book.get_toc()], [1, 1, 2])
                self.assertEqual(book[0].rect, pymupdf.Rect(0, 0, 180, 120))
                self.assertEqual(book[1].rect, pymupdf.Rect(0, 0, 120, 180))
                pix = book[0].get_pixmap()
                colors = [pix.pixel(x, 60) for x in (50, 130)]
                self.assertEqual(colors, [(255, 0, 0), (0, 0, 255)] if direction == "ltr"
                                 else [(0, 0, 255), (255, 0, 0)])
                self.assertIn("Page 1", book[0].get_text())
                self.assertIn("Page 2", book[0].get_text())
                self.assertIn("Page 3", book[1].get_text())

    def test_detects_artwork_and_keeps_original_image_bytes(self):
        with Image.new("RGB", (240, 180)) as scene:
            draw = ImageDraw.Draw(scene)
            for y in range(180):
                draw.line((0, y, 239, y), fill=(y, 255-y, (2*y) % 256))
            draw.polygon([(40, 10), (210, 150), (190, 170), (20, 30)], fill="navy")
            halves = []
            for x in (0, 120):
                with scene.crop((x, 0, x+120, 180)) as half:
                    data = io.BytesIO()
                    half.save(data, format="JPEG", quality=95)
                    halves.append(data.getvalue())
        for direction in ("ltr", "rtl"):
            with pymupdf.open() as source:
                for data in halves if direction == "ltr" else halves[::-1]:
                    page = source.new_page(width=120, height=180)
                    page.insert_image(page.rect, stream=data)
                source.save(self.source)
            messages = []
            output, count = convert_pdf_to_pdf(self.source, overwrite=True,
                                               reading_direction=direction, progress=messages.append)
            self.assertEqual(count, 1, messages)
            self.assertIn("Detected spreads: 1-2", messages)
            with pymupdf.open(output) as book:
                self.assertGreater(book[0].rect.width, book[0].rect.height)
                copied = [book.extract_image(item[0])["image"] for item in book[0].get_images()]
                self.assertCountEqual(copied, halves)
            _, count = convert_pdf_to_pdf(self.source, overwrite=True, spreads="")
            self.assertEqual(count, 2)

    def test_rotation_crop_and_blank_page_rendering(self):
        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation):
                with pymupdf.open() as book:
                    page = book.new_page(width=180, height=240)
                    page.draw_rect(page.rect, color=None, fill=(1, 0, 0))
                    page.draw_rect(pymupdf.Rect(30, 40, 90, 120), color=None, fill=(0, 0, 1))
                    page.set_cropbox(pymupdf.Rect(30, 40, 150, 220))
                    page.set_rotation(rotation)
                    book.new_page(width=120, height=180)
                    book.save(self.source)
                output, count = convert_pdf_to_pdf(self.source, spreads="", overwrite=True)
                self.assertEqual(count, 2)
                with pymupdf.open(self.source) as original, pymupdf.open(output) as result:
                    rect = original[0].rect
                    scale = min(120 / rect.width, 180 / rect.height)
                    expected = original[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale))
                    actual = result[0].get_pixmap()
                    x = round((120 - rect.width * scale) / 2)
                    y = round((180 - rect.height * scale) / 2)
                    for px, py in ((10, 10), (expected.width-10, 10),
                                   (10, expected.height-10), (expected.width-10, expected.height-10)):
                        self.assertEqual(actual.pixel(x+px, y+py), expected.pixel(px, py))
                    self.assertEqual(result[1].get_text(), "")
                    self.assertEqual(result[1].get_pixmap().pixel(50, 50), (255, 255, 255))

    def test_annotations_preserved_as_artwork(self):
        with pymupdf.open() as book:
            page = book.new_page(width=120, height=180)
            annotation = page.add_rect_annot(pymupdf.Rect(20, 20, 100, 160))
            annotation.set_colors(fill=(0, 1, 0))
            annotation.update()
            book.save(self.source)
        output, _ = convert_pdf_to_pdf(self.source, spreads="")
        with pymupdf.open(output) as book:
            self.assertEqual(book[0].get_pixmap().pixel(60, 90), (0, 255, 0))

    def test_bad_arguments_and_source_aliases(self):
        self.make_pdf()
        for specification in ("0-1", "1-3", "2-3", "1-2,1-2", "bad"):
            with self.subTest(specification=specification), self.assertRaises(ValueError):
                convert_pdf_to_pdf(self.source, spreads=specification)
        for threshold in (0, -1, 2, float("nan")):
            with self.assertRaises(ValueError):
                convert_pdf_to_pdf(self.source, spread_threshold=threshold)
        with self.assertRaises(ValueError):
            convert_pdf_to_pdf(self.source, reading_direction="auto")
        with self.assertRaises(ValueError):
            convert_pdf_to_pdf(self.source, output=self.folder / "bad.txt")
        with self.assertRaisesRegex(ValueError, "source PDF"):
            convert_pdf_to_pdf(self.source, output=self.source, overwrite=True)
        alias = self.folder / "alias.pdf"
        alias.hardlink_to(self.source)
        with self.assertRaisesRegex(ValueError, "source PDF"):
            convert_pdf_to_pdf(self.source, output=alias, overwrite=True)

    def test_failure_preserves_output_and_cleans_temporary_file(self):
        self.make_pdf()
        output, _ = convert_pdf_to_pdf(self.source)
        before = output.read_bytes()
        with self.assertRaises(FileExistsError):
            convert_pdf_to_pdf(self.source)
        with patch.object(pymupdf.Page, "show_pdf_page", side_effect=RuntimeError("draw failure")):
            with self.assertRaisesRegex(RuntimeError, "draw failure"):
                convert_pdf_to_pdf(self.source, overwrite=True, spreads="")
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(set(self.folder.iterdir()), {self.source, output})

    def test_encrypted_and_invalid_pdf(self):
        with pymupdf.open() as book:
            book.new_page()
            book.save(self.source, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                      user_pw="secret", owner_pw="owner")
        with self.assertRaisesRegex(ValueError, "Password-protected"):
            convert_pdf_to_pdf(self.source)
        self.source.write_bytes(b"invalid pdf")
        with self.assertRaises((RuntimeError, ValueError)):
            convert_pdf_to_pdf(self.source)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_interactive_forms_rejected_without_modifying_input(self):
        with pymupdf.open() as book:
            page = book.new_page()
            widget = pymupdf.Widget()
            widget.field_name = "Name"
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            widget.field_value = "Original value"
            widget.rect = pymupdf.Rect(20, 20, 160, 50)
            page.add_widget(widget)
            book.save(self.source)
        before = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "Interactive PDF forms"):
            convert_pdf_to_pdf(self.source)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_cli_and_overwrite(self):
        self.make_pdf()
        output = self.folder / "reading copy.pdf"
        script = Path(__file__).resolve().parents[1] / "converters/convert_pdf_to_pdf.py"
        command = [sys.executable, str(script), str(self.source), "-o", str(output), "--spreads", "1-2"]
        for extra, expected in (([], 0), ([], 1), (["--overwrite"], 0)):
            result = subprocess.run(command + extra, capture_output=True, text=True)
            self.assertEqual(result.returncode, expected, result.stderr)
        with pymupdf.open(output) as book:
            self.assertEqual(len(book), 1)

    def test_check_spreads_without_conversion(self):
        with Image.new("RGB", (240, 180)) as scene:
            draw = ImageDraw.Draw(scene)
            for y in range(180):
                draw.line((0, y, 239, y), fill=(y, 255 - y, (2 * y) % 256))
            draw.polygon([(40, 10), (210, 150), (190, 170), (20, 30)], fill="navy")
            halves = []
            for x in (0, 120):
                with scene.crop((x, 0, x + 120, 180)) as half:
                    data = io.BytesIO()
                    half.save(data, format="JPEG", quality=95)
                    halves.append(data.getvalue())
        with pymupdf.open() as source:
            for data in halves:
                page = source.new_page(width=120, height=180)
                page.insert_image(page.rect, stream=data)
            source.save(self.source)
        before = set(self.folder.iterdir())
        self.assertEqual(check_pdf_spreads(self.source), {1})
        self.assertEqual(set(self.folder.iterdir()), before)
        script = Path(__file__).resolve().parents[1] / "converters/convert_pdf_to_pdf.py"
        result = subprocess.run(
            [sys.executable, str(script), str(self.source), "--check-spreads"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Detected spreads: 1-2", result.stdout)
        self.assertIn("Found 1 spread(s).", result.stdout)
        self.assertEqual(set(self.folder.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
