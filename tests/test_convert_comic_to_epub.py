import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image
import pymupdf

from converters.convert_comic_to_epub import check_comic_spreads, convert_comic_to_epub
from converters.convert_epub_to_pdf import inspect_epub


class ComicEpubTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve()
        self.cbz = self.folder / "A & B.CBZ"

    def image(self, fmt, size=(60, 90), **options):
        buffer = io.BytesIO()
        with Image.new("RGB", size, "red") as image:
            image.save(buffer, fmt, **options)
        return buffer.getvalue()

    def test_cbz_package_order_cover_navigation_and_unchanged_images(self):
        cover = self.image("JPEG")
        spread = self.image("PNG", (120, 90))
        with zipfile.ZipFile(self.cbz, "w") as archive:
            archive.writestr("issue/page10.png", spread)
            archive.writestr("issue/page2.JPG", cover)
            archive.writestr("__MACOSX/._page1.png", b"ignored")
            archive.writestr("ComicInfo.xml", b"ignored")
        output, count = convert_comic_to_epub(self.cbz, reading_direction="rtl")
        self.assertEqual((output, count), (self.cbz.with_suffix(".epub"), 2))
        with zipfile.ZipFile(output) as archive:
            first = archive.infolist()[0]
            self.assertEqual((first.filename, first.compress_type), ("mimetype", zipfile.ZIP_STORED))
            self.assertEqual(archive.read(first), b"application/epub+zip")
            title, rtl, images = inspect_epub(archive)
            self.assertEqual(title, "A & B")
            self.assertTrue(rtl)
            self.assertEqual([archive.read(image) for image in images], [cover, spread])
            package = ET.fromstring(archive.read("EPUB/package.opf"))
            layout = package.find(".//{*}meta[@property='rendition:layout']")
            self.assertEqual(layout.text, "pre-paginated")
            item = package.find(".//{*}item[@properties='cover-image']")
            self.assertEqual("EPUB/" + item.get("href"), images[0].filename)
            nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
            links = nav.findall(".//{*}a")
            self.assertEqual([link.text for link in links], ["Cover", "Page 2"])
            for link, size in zip(links, ["width=60, height=90", "width=120, height=90"]):
                page = ET.fromstring(archive.read("EPUB/" + link.get("href")))
                self.assertEqual(page.find(".//{*}meta[@name='viewport']").get("content"), size)

    def test_exif_rotation_and_other_formats_become_png(self):
        exif = Image.Exif()
        exif[274] = 6
        with zipfile.ZipFile(self.cbz, "w") as archive:
            archive.writestr("1.jpg", self.image("JPEG", exif=exif))
            archive.writestr("2.bmp", self.image("BMP"))
        output, _ = convert_comic_to_epub(self.cbz, title="Override <1>")
        with zipfile.ZipFile(output) as archive:
            title, rtl, images = inspect_epub(archive)
            self.assertEqual(title, "Override <1>")
            self.assertFalse(rtl)
            self.assertEqual(len(images), 2)
            for entry, size in zip(images, [(90, 60), (60, 90)]):
                with Image.open(io.BytesIO(archive.read(entry))) as image:
                    self.assertEqual((image.format, image.size), ("PNG", size))
                    self.assertEqual(image.getexif().get(274, 1), 1)

    def test_pdf_renders_visible_pages_in_order_with_metadata(self):
        source = self.folder / "comic.pdf"
        with pymupdf.open() as book:
            book.set_metadata({"title": "Book & Co.", "author": "A. Artist"})
            page = book.new_page(width=100, height=200)
            page.draw_rect(page.rect, fill=(1, 0, 0))
            page = book.new_page(width=100, height=200)
            page.draw_rect(pymupdf.Rect(0, 0, 100, 150), fill=(0, 0, 1))
            page.set_cropbox(pymupdf.Rect(0, 0, 100, 150))
            page.set_rotation(90)
            book.save(str(source))
        original = source.read_bytes()
        output, count = convert_comic_to_epub(source, self.folder / "out.epub", pdf_long_edge=300)
        self.assertEqual(count, 2)
        self.assertEqual(source.read_bytes(), original)
        with zipfile.ZipFile(output) as archive:
            title, rtl, images = inspect_epub(archive)
            self.assertEqual(title, "Book & Co.")
            package = ET.fromstring(archive.read("EPUB/package.opf"))
            self.assertEqual(package.findtext(".//{*}creator"), "A. Artist")
            self.assertEqual(len(images), 2)
            for entry, size, channel in zip(images, [(150, 300), (300, 200)], [0, 2]):
                with Image.open(io.BytesIO(archive.read(entry))) as image:
                    self.assertEqual((image.format, image.size), ("JPEG", size))
                    self.assertGreater(image.getpixel((50, 50))[channel], 240)

    def make_split_comic(self, suffix, rtl=False):
        # Only the two inner edges share this pattern, so direction matters.
        halves = []
        for x, color in [(70, "red"), (0, "blue")]:
            with Image.new("RGB", (80, 120), color) as image:
                image.paste("white", (x, 0, x + 10, 120))
                image.paste("black", (x, 15, x + 10, 45))
                image.paste("navy", (x, 66, x + 10, 113))
                data = io.BytesIO()
                image.save(data, "PNG")
                halves.append(data.getvalue())
        if rtl:
            halves.reverse()
        pages = [self.image("PNG", (80, 120)), *halves, self.image("PNG", (80, 120))]
        source = self.folder / f"split.{suffix}"
        if suffix == "cbz":
            with zipfile.ZipFile(source, "w") as archive:
                for i, data in enumerate(pages):
                    archive.writestr(f"{i}.png", data)
        else:
            with pymupdf.open() as book:
                for data in pages:
                    page = book.new_page(width=80, height=120)
                    page.insert_image(page.rect, stream=data)
                book.save(source)
        return source

    def test_spread_detection_placement_and_navigation(self):
        for suffix in ("cbz", "pdf"):
            for direction in ("ltr", "rtl"):
                with self.subTest(suffix=suffix, direction=direction):
                    source = self.make_split_comic(suffix, rtl=direction == "rtl")
                    opposite = "rtl" if direction == "ltr" else "ltr"
                    self.assertEqual(check_comic_spreads(source, reading_direction=opposite), set())
                    self.assertEqual(check_comic_spreads(source, reading_direction=direction), {2})
                    messages = []
                    output, count = convert_comic_to_epub(
                        source, reading_direction=direction, overwrite=True,
                        pdf_long_edge=120, progress=messages.append)
                    self.assertIn("Detected spreads: 2-3", messages)
                    self.assertEqual(count, 3)
                    with zipfile.ZipFile(output) as archive:
                        _, rtl, images = inspect_epub(archive)
                        self.assertEqual(rtl, direction == "rtl")
                        self.assertEqual(len(images), 3)
                        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
                        links = nav.findall(".//{*}a")
                        self.assertEqual(len(links), 3)
                        page = ET.fromstring(archive.read("EPUB/" + links[1].get("href")))
                        self.assertEqual(page.find(".//{*}meta").get("content"), "width=160, height=120")
                        with Image.open(io.BytesIO(archive.read(images[1]))) as spread:
                            self.assertEqual(spread.size, (160, 120))
                            self.assertGreater(spread.getpixel((20, 60))[0], 240)
                            self.assertGreater(spread.getpixel((140, 60))[2], 240)
                            for x in (79, 80):
                                self.assertLess(max(spread.getpixel((x, 23))), 10)
                    _, separate = convert_comic_to_epub(source, overwrite=True, spreads="",
                                                        reading_direction=direction, pdf_long_edge=120)
                    self.assertEqual(separate, 4)

    def test_explicit_pairs_replace_detection_and_scale_to_common_height(self):
        source = self.make_split_comic("cbz")
        with zipfile.ZipFile(source, "a") as archive:
            archive.writestr("4.png", self.image("PNG", (160, 240)))
        output, count = convert_comic_to_epub(source, spreads="4-5")
        self.assertEqual(count, 4)
        with zipfile.ZipFile(output) as archive:
            _, _, images = inspect_epub(archive)
            with Image.open(io.BytesIO(archive.read(images[-1]))) as image:
                self.assertEqual(image.size, (320, 240))
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            convert_comic_to_epub(source, spreads="1-2,2-3", overwrite=True)
        with self.assertRaisesRegex(ValueError, "threshold"):
            check_comic_spreads(source, spread_threshold=0)

    def test_preview_and_override_cli(self):
        source = self.make_split_comic("cbz", rtl=True)
        script = Path(__file__).resolve().parents[1] / "converters/convert_comic_to_epub.py"
        command = [sys.executable, str(script), str(source), "--reading-direction", "rtl"]
        result = subprocess.run(command + ["--check-spreads"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Detected spreads: 2-3", result.stdout)
        self.assertEqual(list(self.folder.iterdir()), [source])
        for options, count in [(["--no-auto-spreads"], 4), (["--spreads", "1-2,3-4"], 2)]:
            result = subprocess.run(command + options + ["--overwrite"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"Converted {count} pages", result.stdout)

    def test_failed_overwrite_preserves_existing_epub(self):
        with zipfile.ZipFile(self.cbz, "w") as archive:
            archive.writestr("1.png", self.image("PNG"))
        output, _ = convert_comic_to_epub(self.cbz)
        original = output.read_bytes()
        with self.assertRaises(FileExistsError):
            convert_comic_to_epub(self.cbz)
        with zipfile.ZipFile(self.cbz, "a") as archive:
            archive.writestr("2.png", b"broken")
        with self.assertRaisesRegex(ValueError, "2.png"):
            convert_comic_to_epub(self.cbz, overwrite=True, spreads="1-2")
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(set(self.folder.iterdir()), {self.cbz, output})

    def test_rejects_source_alias_invalid_options_and_empty_book(self):
        with zipfile.ZipFile(self.cbz, "w") as archive:
            archive.writestr("notes.txt", "no pages")
        alias = self.folder / "alias.epub"
        alias.symlink_to(self.cbz)
        with self.assertRaisesRegex(ValueError, "source"):
            convert_comic_to_epub(self.cbz, alias, overwrite=True)
        with self.assertRaisesRegex(ValueError, "reading direction|Reading direction"):
            convert_comic_to_epub(self.cbz, reading_direction="other")
        with self.assertRaisesRegex(ValueError, "long edge"):
            convert_comic_to_epub(self.cbz, pdf_long_edge=0)
        with self.assertRaisesRegex(ValueError, "No supported images"):
            convert_comic_to_epub(self.cbz)
        self.assertFalse(self.cbz.with_suffix(".epub").exists())


if __name__ == "__main__":
    unittest.main()
