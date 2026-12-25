import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image
import pymupdf

from converters.convert_comic_to_epub import convert_comic_to_epub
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
            convert_comic_to_epub(self.cbz, overwrite=True)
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
