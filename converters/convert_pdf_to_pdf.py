"""Reformat comic PDFs onto portrait pages, joining spread halves on landscape pages."""

import argparse
import os
from pathlib import Path
import tempfile

from PIL import Image
import pymupdf

if __package__:
    from .convert_cbz_to_pdf import (detect_profile_spreads, edge_profile,
                                     format_spread_pairs, spread_starts)
else:
    from convert_cbz_to_pdf import (detect_profile_spreads, edge_profile,
                                    format_spread_pairs, spread_starts)


def page_profiles(book, progress=None):
    """Render bounded previews for detection only; output uses original PDF data."""
    for index, page in enumerate(book):
        width, height = page.rect.width, page.rect.height
        profile = None
        if width < height:
            scale = 768 / max(width, height)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale),
                                     colorspace=pymupdf.csRGB, alpha=False)
            with Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples) as image:
                profile = (width / height, edge_profile(image), edge_profile(image, right=True))
        yield profile
        if progress and (index + 1) % 50 == 0:
            progress(f"Inspected {index + 1}/{len(book)} PDF pages for spreads.")


def open_comic_pdf(source, reading_direction="ltr"):
    """Validate a comic PDF and return (resolved path, opened document)."""
    source = Path(source).expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise ValueError(f"Not a PDF file: {source}")
    if reading_direction not in {"ltr", "rtl"}:
        raise ValueError("Reading direction must be ltr or rtl.")
    book = pymupdf.open(str(source))
    try:
        if not book.is_pdf:
            raise ValueError("The source must contain a PDF document.")
        if book.needs_pass:
            raise ValueError("Password-protected PDFs are not supported. Supply an unlocked copy.")
        if not len(book):
            raise ValueError("The PDF has no pages.")
        if book.is_form_pdf:
            raise ValueError("Interactive PDF forms are not supported by the comic converter.")
        return source, book
    except Exception:
        book.close()
        raise


def check_pdf_spreads(source, spread_threshold=0.08, progress=None, reading_direction="ltr"):
    """Detect spreads in a comic PDF without writing output; return 1-based starts."""
    source, book = open_comic_pdf(source, reading_direction)
    try:
        starts = detect_profile_spreads(page_profiles(book, progress), spread_threshold,
                                        reading_direction == "rtl")
    finally:
        book.close()
    if progress:
        progress(f"Detected spreads: {format_spread_pairs(starts)}")
    return starts


def convert_pdf_to_pdf(source, output=None, overwrite=False, spreads=None,
                       spread_threshold=0.08, progress=None, reading_direction="ltr"):
    """Return (output path, page count) for a comic reading copy.

    Use PDF page order (including covers) for explicit one-based pairs. Full
    visible pages, including their existing crop and rotation, fit proportionally
    onto the first page's portrait paper size; joined spreads use landscape paper. The source is never overwritten.
    Text, vectors and original images remain PDF content, not rendered previews.
    Annotation appearances are baked into the reading copy; interactive forms
    are rejected. Links and other document-level interactive features are omitted.
    """
    source, book = open_comic_pdf(source, reading_direction)
    try:
        output = (Path(output).expanduser().absolute() if output else
                  source.with_name(f"{source.stem}-converted.pdf"))
        if output.suffix.lower() != ".pdf":
            raise ValueError("The output filename must end in .pdf.")
        if output.resolve() == source or (output.exists() and os.path.samefile(source, output)):
            raise ValueError("The output must not replace the source PDF.")
        if output.exists() and not overwrite:
            raise FileExistsError(f"Output already exists: {output}. Use --overwrite to replace it.")

        # Work only on the in-memory document. Preserve visible annotation art
        # because show_pdf_page does not copy annotations itself.
        book.bake(annots=True, widgets=False)
        starts = (detect_profile_spreads(page_profiles(book, progress), spread_threshold,
                                         reading_direction == "rtl")
                  if spreads is None else spread_starts(spreads, len(book)))
        if progress:
            progress(f"{'Detected' if spreads is None else 'Selected'} spreads: "
                     f"{format_spread_pairs(starts)}")
        with tempfile.NamedTemporaryFile(
            dir=output.parent, prefix=f".{output.stem}-", suffix=".pdf", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with pymupdf.open() as result:
                page_map = {}
                index = 0
                while index < len(book):
                    group_size = 2 if index + 1 in starts else 1
                    numbers = list(range(index, index + group_size))
                    first = book[index].rect
                    page_width, page_height = sorted((first.width, first.height),
                                                     reverse=group_size == 2)
                    if reading_direction == "rtl":
                        numbers.reverse()
                    sizes = [book[number].rect for number in numbers]
                    ratios = [size.width / size.height for size in sizes]
                    draw_height = min(page_height, page_width / sum(ratios))
                    x = (page_width - draw_height * sum(ratios)) / 2
                    y = (page_height - draw_height) / 2
                    target = result.new_page(width=page_width, height=page_height)
                    for number, ratio in zip(numbers, ratios):
                        page_map[number + 1] = len(result)
                        draw_width = draw_height * ratio
                        original = book[number]
                        rotation = original.rotation
                        # show_pdf_page uses unrotated source coordinates. Apply
                        # the original clockwise PDF rotation explicitly.
                        original.set_rotation(0)
                        try:
                            if original.get_contents():
                                target.show_pdf_page(
                                    pymupdf.Rect(x, y, x + draw_width, y + draw_height),
                                    book, number, rotate=-rotation,
                                )
                        finally:
                            original.set_rotation(rotation)
                        x += draw_width
                    index += group_size
                    if progress and len(result) % 50 == 0:
                        progress(f"Wrote {len(result)}/{len(book) - len(starts)} PDF pages.")
                result.set_metadata({key: value for key, value in book.metadata.items()
                                     if key in {"title", "author", "subject", "keywords", "creator"}
                                     and value})
                toc = [[level, title, page_map[page]] for level, title, page in book.get_toc()
                       if page in page_map]
                # Skipped external destinations can leave gaps in outline depth.
                previous_level = 0
                for item in toc:
                    item[0] = min(item[0], previous_level + 1)
                    previous_level = item[0]
                if toc:
                    result.set_toc(toc)
                result.save(str(temporary_path), garbage=3, deflate=True)
                count = len(result)
            if overwrite:
                os.replace(temporary_path, output)
            else:
                os.link(temporary_path, output)
        finally:
            temporary_path.unlink(missing_ok=True)
    finally:
        book.close()
    return output, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Comic PDF to reformat.")
    parser.add_argument("-o", "--output", help="Output PDF (default: <source>-converted.pdf).")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output PDF.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--spreads", help="Join adjacent PDF pages, e.g. 2-3,12-13; "
                           "1-based positions including the cover, not printed page numbers.")
    selection.add_argument("--no-auto-spreads", dest="spreads", action="store_const", const="",
                           help="Keep each source page separate.")
    selection.add_argument("--check-spreads", action="store_true",
                           help="Report detected spreads and exit without writing a PDF.")
    parser.add_argument("--spread-threshold", type=float, default=0.08,
                        help="Maximum normalized edge difference (default: 0.08); lower is stricter.")
    parser.add_argument("--reading-direction", choices=("ltr", "rtl"), default="ltr",
                        help="Direction for detecting and placing pairs (default: ltr).")
    args = parser.parse_args()
    try:
        if args.check_spreads:
            starts = check_pdf_spreads(
                args.source, args.spread_threshold,
                progress=lambda message: print(message, flush=True),
                reading_direction=args.reading_direction,
            )
            print(f"Found {len(starts)} spread(s).")
            return
        output, count = convert_pdf_to_pdf(
            args.source, args.output, args.overwrite, args.spreads, args.spread_threshold,
            progress=lambda message: print(message, flush=True),
            reading_direction=args.reading_direction,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Converted {count} pages into {output}")


if __name__ == "__main__":
    main()
