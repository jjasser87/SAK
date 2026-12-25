"""Convert a CBZ or comic PDF to a fixed-layout EPUB 3, joining matching spread halves."""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import re
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image, ImageOps
import pymupdf

if __package__:
    from .convert_cbz_to_pdf import (comic_image_entries, detect_profile_spreads, detect_spreads,
                                     format_spread_pairs, spread_starts)
    from .convert_pdf_to_pdf import open_comic_pdf, page_profiles
else:
    from convert_cbz_to_pdf import (comic_image_entries, detect_profile_spreads, detect_spreads,
                                    format_spread_pairs, spread_starts)
    from convert_pdf_to_pdf import open_comic_pdf, page_profiles


CONTAINER = """<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""

PAGE = """<html xmlns="http://www.w3.org/1999/xhtml">
  <head>
    <title>{label}</title>
    <meta name="viewport" content="width={width}, height={height}"/>
    <style>
      @page {{ margin: 0; }}
      html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; }}
      img {{ display: block; width: 100%; height: auto; }}
    </style>
  </head>
  <body><img src="{image}" alt="{label}"/></body>
</html>"""


def cbz_page(archive, entry):
    """Keep compatible images byte-for-byte and normalize other first frames to PNG."""
    try:
        data = archive.read(entry)
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if (image.format in {"JPEG", "PNG"} and image.mode != "CMYK"
                    and image.getexif().get(274, 1) == 1 and not getattr(image, "is_animated", False)):
                return image.size, image.format.lower(), data
            with ImageOps.exif_transpose(image) as oriented, oriented.convert("RGBA") as rgba:
                buffer = io.BytesIO()
                rgba.save(buffer, format="PNG")
                return rgba.size, "png", buffer.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Could not read {entry.filename}: {exc}") from exc


def spread_page(halves, fmt):
    """Join two images at a common height, keeping the full art on a landscape canvas."""
    height = max(image.height for image in halves)
    widths = [max(1, round(image.width * height / image.height)) for image in halves]
    width = max(sum(widths), height + 1)
    if Image.MAX_IMAGE_PIXELS and width * height > 2 * Image.MAX_IMAGE_PIXELS:
        raise ValueError("Spread is too large to render. Reduce resolution or use --no-auto-spreads.")
    with Image.new("RGB", (width, height), "white") as canvas:
        x = (width - sum(widths)) // 2
        for image, part_width in zip(halves, widths):
            with ExitStack() as stack:
                if image.mode != "RGB" or "transparency" in image.info:
                    image = stack.enter_context(image.convert("RGBA"))
                if image.height != height:
                    image = stack.enter_context(image.resize((part_width, height), Image.Resampling.LANCZOS))
                canvas.paste(image, (x, 0), image if image.mode == "RGBA" else None)
            x += part_width
        data = io.BytesIO()
        canvas.save(data, format=fmt, quality=92)
        return canvas.size, fmt, data.getvalue()


def cbz_group(archive, entries, indices):
    if len(indices) == 1:
        return cbz_page(archive, entries[indices[0]])
    with ExitStack() as stack:
        halves = []
        for index in indices:
            entry = entries[index]
            try:
                with archive.open(entry) as stream, Image.open(stream) as image:
                    halves.append(stack.enter_context(ImageOps.exif_transpose(image)))
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                raise ValueError(f"Could not read {entry.filename}: {exc}") from exc
        return spread_page(halves, "png")


def pdf_group(book, indices, long_edge):
    """Render each visible source page at the requested resolution and encode once."""
    with ExitStack() as stack:
        halves = []
        for index in indices:
            page = book[index]
            scale = long_edge / max(page.rect.width, page.rect.height)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            size = pixmap.width, pixmap.height
            if len(indices) == 1:
                return size, "jpeg", pixmap.tobytes("jpeg", jpg_quality=92)
            halves.append(stack.enter_context(Image.frombytes("RGB", size, pixmap.samples)))
        return spread_page(halves, "jpeg")


def page_groups(count, starts, rtl):
    """Translate one-based spread starts to zero-based indices in visual order."""
    index = 0
    while index < count:
        if index + 1 in starts:
            yield (index + 1, index) if rtl else (index, index + 1)
            index += 2
        else:
            yield (index,)
            index += 1


def resolve_comic(source, reading_direction):
    source = Path(source).expanduser().resolve()
    if not source.is_file() or source.suffix.lower() not in {".cbz", ".pdf"}:
        raise ValueError(f"Expected a CBZ or PDF file: {source}")
    if reading_direction not in {"ltr", "rtl"}:
        raise ValueError("Reading direction must be ltr or rtl.")
    return source


def prepare_comic(stack, source, reading_direction, spreads, threshold, progress, pdf_long_edge=2400):
    """Select pairs and defer rendering so preview and conversion use the same detection."""
    rtl = reading_direction == "rtl"
    if source.suffix.lower() == ".cbz":
        archive = stack.enter_context(zipfile.ZipFile(source))
        entries = comic_image_entries(archive)
        metadata = {}
        count = len(entries)
        starts = (detect_spreads(archive, entries, threshold, progress, rtl)
                  if spreads is None else spread_starts(spreads, count))
        pages = (cbz_group(archive, entries, group) for group in page_groups(count, starts, rtl))
    else:
        _, book = open_comic_pdf(source, reading_direction)
        stack.callback(book.close)
        metadata = book.metadata
        count = len(book)
        starts = (detect_profile_spreads(page_profiles(book, progress), threshold, rtl)
                  if spreads is None else spread_starts(spreads, count))
        pages = (pdf_group(book, group, pdf_long_edge) for group in page_groups(count, starts, rtl))
    if progress:
        progress(f"{'Detected' if spreads is None else 'Selected'} spreads: "
                 f"{format_spread_pairs(starts)}")
    return starts, pages, count - len(starts), metadata


def check_comic_spreads(source, spread_threshold=0.08, progress=None, reading_direction="ltr"):
    """Return one-based spread starts without writing an EPUB."""
    source = resolve_comic(source, reading_direction)
    with ExitStack() as stack:
        starts, _, _, _ = prepare_comic(stack, source, reading_direction, None, spread_threshold, progress)
        return starts


def metadata_text(value):
    """Remove characters disallowed in XML 1.0 from filenames and PDF metadata."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", value or "").strip()


def write_epub(archive, pages, count, title, author, direction, progress):
    """Write the images incrementally, retaining only the package and navigation XML."""
    archive.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
    archive.writestr("META-INF/container.xml", CONTAINER)
    package = ET.Element("package", {
        "xmlns": "http://www.idpf.org/2007/opf", "version": "3.0", "unique-identifier": "uid",
    })
    metadata = ET.SubElement(package, "metadata", {"xmlns:dc": "http://purl.org/dc/elements/1.1/"})
    ET.SubElement(metadata, "dc:identifier", id="uid").text = uuid.uuid4().urn
    ET.SubElement(metadata, "dc:title").text = title
    ET.SubElement(metadata, "dc:language").text = "und"
    if author:
        ET.SubElement(metadata, "dc:creator").text = author
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ET.SubElement(metadata, "meta", property="dcterms:modified").text = modified
    ET.SubElement(metadata, "meta", property="rendition:layout").text = "pre-paginated"
    ET.SubElement(metadata, "meta", property="rendition:spread").text = "none"
    manifest = ET.SubElement(package, "manifest")
    spine = ET.SubElement(package, "spine", {"page-progression-direction": direction})
    xhtml = {"media-type": "application/xhtml+xml"}
    ET.SubElement(manifest, "item", id="nav", href="nav.xhtml", properties="nav", **xhtml)
    nav = ET.Element("html", {
        "xmlns": "http://www.w3.org/1999/xhtml", "xmlns:epub": "http://www.idpf.org/2007/ops",
    })
    ET.SubElement(ET.SubElement(nav, "head"), "title").text = "Contents"
    toc = ET.SubElement(ET.SubElement(nav, "body"), "nav", {"epub:type": "toc"})
    ET.SubElement(toc, "h1").text = "Contents"
    links = ET.SubElement(toc, "ol")

    for number, ((width, height), fmt, data) in enumerate(pages, 1):
        page_id = f"page{number:04d}"
        filename = f"{page_id}.xhtml"
        image = f"images/{page_id}.{fmt}"
        label = "Cover" if number == 1 else f"Page {number}"
        archive.writestr(f"EPUB/{image}", data, compress_type=zipfile.ZIP_STORED)
        archive.writestr(f"EPUB/{filename}", PAGE.format(
            width=width, height=height, image=image, label=label))
        item = ET.SubElement(manifest, "item", {"media-type": f"image/{fmt}"},
                             id=f"image{number}", href=image)
        if number == 1:
            item.set("properties", "cover-image")
        ET.SubElement(manifest, "item", id=page_id, href=filename, **xhtml)
        ET.SubElement(spine, "itemref", idref=page_id)
        ET.SubElement(ET.SubElement(links, "li"), "a", href=filename).text = label
        if progress and number % 50 == 0:
            progress(f"Wrote {number}/{count} EPUB pages.")

    archive.writestr("EPUB/nav.xhtml", ET.tostring(nav, encoding="utf-8"))
    archive.writestr("EPUB/package.opf", ET.tostring(package, encoding="utf-8"))


def convert_comic_to_epub(source, output=None, overwrite=False, reading_direction="ltr",
                          pdf_long_edge=2400, title=None, progress=None, spreads=None,
                          spread_threshold=0.08):
    """Return (output path, page count). Set spreads to '2-3,5-6' to override or '' to disable."""
    source = resolve_comic(source, reading_direction)
    if not 1 <= pdf_long_edge <= 8192:
        raise ValueError("PDF long edge must be between 1 and 8192 pixels.")
    output = Path(output).expanduser().absolute() if output else source.with_suffix(".epub")
    if output.suffix.lower() != ".epub":
        raise ValueError("The output filename must end in .epub.")
    if output.exists() and output.samefile(source):
        raise ValueError("The output must not replace the source.")
    if output.exists() and not overwrite:
        raise FileExistsError(f"Output already exists: {output}. Use --overwrite to replace it.")

    with ExitStack() as stack:
        _, pages, count, metadata = prepare_comic(
            stack, source, reading_direction, spreads, spread_threshold, progress, pdf_long_edge)
        author = metadata_text(metadata.get("author"))
        title = metadata_text(title or metadata.get("title")) or metadata_text(source.stem) or "Comic"
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".epub", delete=False) as temp:
            temporary_path = Path(temp.name)
            stack.callback(temporary_path.unlink, missing_ok=True)
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as epub:
                write_epub(epub, pages, count, title, author, reading_direction, progress)
        if overwrite:
            os.replace(temporary_path, output)
        else:
            os.link(temporary_path, output)
    return output, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="CBZ archive or comic PDF.")
    parser.add_argument("-o", "--output", help="Output EPUB (default: beside the source).")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing EPUB.")
    parser.add_argument("--title", help="Override the PDF title or filename.")
    parser.add_argument("--reading-direction", choices=("ltr", "rtl"), default="ltr",
                        help="Page turn direction and spread placement (default: ltr).")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--spreads", help="Join only these adjacent pairs, e.g. 2-3,12-13. "
                           "Count from 1 including the cover.")
    selection.add_argument("--no-auto-spreads", dest="spreads", action="store_const", const="",
                           help="Keep each source page separate.")
    selection.add_argument("--check-spreads", action="store_true",
                           help="Report detected pairs without writing an EPUB.")
    parser.add_argument("--spread-threshold", type=float, default=0.08,
                        help="Maximum normalized edge difference (default: 0.08). Lower is stricter.")
    parser.add_argument("--pdf-long-edge", type=int, default=2400,
                        help="Render PDF pages with this many pixels on the long edge (default: 2400).")
    args = vars(parser.parse_args())

    def progress(message):
        print(message, flush=True)

    try:
        if args.pop("check_spreads"):
            starts = check_comic_spreads(args["source"], args["spread_threshold"], progress,
                                         args["reading_direction"])
            print(f"Found {len(starts)} spread(s).")
            return
        output, count = convert_comic_to_epub(**args, progress=progress)
    except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Converted {count} pages into {output}")


if __name__ == "__main__":
    main()
