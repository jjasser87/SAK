import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from converters.convert_md_to_docx import convert_md_to_docx, main


class MarkdownConversionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "my notes.md"
        self.source.write_text("# Caf\u00e9\n\n**Bold**\n\n| A | B |\n|---|---|\n|1|2|", encoding="utf-8")

    def test_word_formatting(self):
        target = self.root / "custom.docx"
        self.assertEqual(main([str(self.source), "-o", str(target)]), 0)
        with ZipFile(target) as doc:
            root = ElementTree.fromstring(doc.read("word/document.xml"))
        self.assertIn("Caf\u00e9", "".join(root.itertext()))
        for tag in ("b", "tbl"):
            self.assertIsNotNone(root.find(f".//{{*}}{tag}"))

    def test_batch_preserves_existing_and_continues(self):
        target = self.source.with_suffix(".docx")
        target.write_bytes(b"keep")
        (self.root / "other.MD").write_text("Hello")
        self.assertEqual(main([str(self.root)]), 1)
        self.assertEqual(target.read_bytes(), b"keep")
        self.assertTrue((self.root / "other.docx").is_file())
        convert_md_to_docx(self.source, overwrite=True)
        with ZipFile(target) as doc:
            self.assertIn("word/document.xml", doc.namelist())

    def test_rejects_invalid_output(self):
        with self.assertRaises(ValueError):
            convert_md_to_docx(self.source, self.source, overwrite=True)
