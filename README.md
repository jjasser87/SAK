# Swiss Army Knife (SAK)

A collection of utility scripts for miscellaneous tasks.

## Table of Contents
- [Benchmarks](#benchmarks)
- [Markdown to Word](#markdown-to-word)
- [PDF Converters](#pdf-converters)
- [Comic EPUB Converter](#comic-epub-converter)
- [Image Converters](#image-converters)
- [Article Extractor](#article-extractor)
- [Requirements](#requirements)
- [Calendar Sync](#calendar-sync)

## Benchmarks

Located in the `benchmarks/` directory, these scripts help you run local performance comparisons.

### 1. `benchmark_cpu.py`
Runs a simple CPU benchmark using prime counting, Monte Carlo Pi estimation, and SHA-256 hashing.
- **Usage**: `python benchmarks/benchmark_cpu.py`
- **Options**:
  - `--repeats` to control how many times each benchmark runs
  - `--prime-limit` to adjust the prime-counting workload
  - `--pi-iterations` to adjust the Monte Carlo workload
  - `--hash-rounds` and `--hash-block-size` to adjust the hashing workload

## Markdown to Word

Convert UTF-8 Markdown to editable Word documents with GitHub-style headings, lists, tables, links, and code blocks. Install the bundled Pandoc engine with `python -m pip install pypandoc_binary`. Word is optional.

```sh
python converters/convert_md_to_docx.py notes.md
python converters/convert_md_to_docx.py notes.md -o report.docx
python converters/convert_md_to_docx.py articles --overwrite
```

With no arguments, the converter processes all `.md` and `.markdown` files in the current directory, excluding subdirectories. It saves each document beside its source and preserves existing files unless you pass `--overwrite`. Use trusted Markdown files because Pandoc can read local images and download remote images.

## PDF Converters

Located in the `converters/` directory, these scripts help you convert different file formats to PDF. Image-to-image converters are listed under [Image Converters](#image-converters).

### 1. `convert_docx_to_pdf.py`
Converts `.docx` files to `.pdf` using LibreOffice or Microsoft Word on macOS.
- **Usage**: 
  - `python converters/convert_docx_to_pdf.py` (converts all `.docx` files in the current directory)
  - `python converters/convert_docx_to_pdf.py <filename>.docx` (converts a specific file)
  - `python converters/convert_docx_to_pdf.py --engine auto <filename>.docx` (prefers LibreOffice and falls back to Microsoft Word on macOS)
  - `python converters/convert_docx_to_pdf.py --engine word <filename>.docx` (forces Microsoft Word on macOS)
- **Dependency**: Requires LibreOffice in your PATH, or Microsoft Word installed at `/Applications/Microsoft Word.app` on macOS.

### 2. `convert_jpg_to_pdf.py`
Converts `.jpg` and `.jpeg` files to `.pdf`.
- **Usage**: `python converters/convert_jpg_to_pdf.py` (converts all `.jpg`/`.jpeg` files in the current directory)
- **Dependency**: Requires `Pillow`.

### 3. `convert_png_to_pdf.py`
Converts `.png` files to `.pdf`.
- **Usage**: 
  - `python converters/convert_png_to_pdf.py` (converts all `.png` files in the current directory)
  - `python converters/convert_png_to_pdf.py <filename>.png` (converts a specific file)
- **Dependency**: Requires `Pillow`.

### 4. `convert_r_to_pdf.py`
Converts `.R` scripts to paginated `.pdf` files by laying out the source code in a monospaced PDF document.
- **Usage**:
  - `python converters/convert_r_to_pdf.py` (converts all `.R` files in the current directory)
  - `python converters/convert_r_to_pdf.py <filename>.R` (converts a specific file)
- **Dependency**: Requires `reportlab`.

### 5. `combine_images_to_pdf.py`
Combines the images in a folder into one PDF, with one image per page.
- **Usage**:
  - `python converters/combine_images_to_pdf.py "/path/to/images"` (creates `/path/to/images/images.pdf`)
  - `python converters/combine_images_to_pdf.py "/path/to/images" -o album.pdf`
  - `python converters/combine_images_to_pdf.py "/path/to/images" --recursive` (includes subfolders)
  - Add `--overwrite` to replace an existing output PDF.
- **Ordering**: Natural, case-insensitive filename order (`image2` before `image10`); recursive mode sorts by relative path.
- **Images**: Accepts readable image extensions supported by the installed Pillow, including JPEG, PNG, BMP, GIF, TIFF, and WebP. Other files are ignored. Animated images and multi-page TIFFs use their first frame only. A corrupt or unreadable image stops conversion with an error and leaves any existing PDF intact.
- **Pages**: Each page matches its image dimensions at 72 pixels per inch, with EXIF orientation applied and transparent areas rendered on white. Subfolders are excluded unless `--recursive` is supplied. The output's parent folder must already exist.
- **Dependencies**: Requires `Pillow` and `reportlab` (both in `requirements.txt`).

### 6. `convert_cbz_to_pdf.py`
Converts a CBZ comic archive into a PDF. By default, it compares adjacent image edges to detect and join two-page spreads on one landscape page (width greater than height), so a spread fills the screen when the device is rotated. Single pages stay portrait, and wide images already containing a spread also fit on portrait pages.
- **Usage**:
  - `python converters/convert_cbz_to_pdf.py "comic.cbz"` (creates `comic.pdf` beside the archive)
  - `python converters/convert_cbz_to_pdf.py "comic.cbz" -o "reading copy.pdf"`
  - `python converters/convert_cbz_to_pdf.py "comic.cbz" --spreads "2-3,12-13"` (joins images 2 and 3, and images 12 and 13, side by side)
  - `python converters/convert_cbz_to_pdf.py "comic.cbz" --no-auto-spreads` (keeps every source image separate)
  - `python converters/convert_cbz_to_pdf.py "comic.cbz" --spread-threshold 0.05` (stricter automatic matching; default is 0.08)
  - `python converters/convert_cbz_to_pdf.py "comic.cbz" --check-spreads` (report detected pairs without writing a PDF)
  - Add `--overwrite` to replace an existing PDF.
- **Layout**: Wide images are scaled proportionally and centered on portrait paper, with white space above and below; nothing is split, cropped, or rotated. Portrait images retain their dimensions at 72 pixels per inch; wide images use their dimensions swapped as the paper size. Square images use square pages. EXIF orientation is applied and transparency is rendered on white.
- **Automatic detection**: Compares vertical color profiles at the right edge of one portrait image and the left edge of the next, independent of filenames, page parity, and image resolution. Requires varied, closely matching edges with consistent alignment; rejects uniform margins and ambiguous overlapping matches. Prints detected pairs and progress. Use `--check-spreads` to run detection alone without writing a PDF. This is a heuristic: cropped, guttered, or misaligned scans may be missed, and similar artwork may produce false matches. Review the pairs; use a lower threshold, `--spreads`, or `--no-auto-spreads` to override detection. No comic-specific page lists are built into the script.
- **Separate spread halves**: `--spreads` replaces automatic detection with your explicit list. It uses 1-based positions in the naturally sorted image list, including the cover, not the comic's printed page numbers. Each pair must be adjacent and cannot overlap another pair. The first image is placed on the left and the second on the right, touching at the seam, scaled proportionally to a common height on a landscape page sized from the first image's dimensions. All unlisted pages remain separate. Original JPEG data is embedded without recompression when no orientation correction is needed.
- **Ordering**: Natural, case-insensitive archive-path order (`page2` before `page10`), including nested folders. Non-image files, hidden entries, and macOS metadata are ignored. Animated images use the first frame only.
- **Safety**: Archive paths are never extracted. A corrupt image stops conversion and leaves any existing PDF intact. The output folder must already exist.
- **Dependencies**: Requires `Pillow` and `reportlab` (both in `requirements.txt`).

### 7. `convert_epub_to_pdf.py`
Converts comic and text EPUBs into PDFs. Chooses the conversion mode automatically from the book's content.
- **Usage**:
  - `python converters/convert_epub_to_pdf.py "book.epub"` (creates `book.pdf` beside the EPUB)
  - `python converters/convert_epub_to_pdf.py "comic.epub" -o "reading copy.pdf"`
  - `python converters/convert_epub_to_pdf.py "comic.epub" --spreads "2-3,12-13"`
  - `python converters/convert_epub_to_pdf.py "comic.epub" --no-auto-spreads`
  - `python converters/convert_epub_to_pdf.py "comic.epub" --spread-threshold 0.05`
  - `python converters/convert_epub_to_pdf.py "comic.epub" --check-spreads` (report detected pairs without writing a PDF)
  - `python converters/convert_epub_to_pdf.py "book.epub" --page-size LETTER --font-size 14`
  - Add `--overwrite` to replace an existing PDF.
- **Comic mode**: When every primary reading-order document contains a single page image without prose or other artwork, uses the same automatic spread detector and layout (portrait pages, landscape spread pages) as the CBZ converter. Supports raster images in XHTML `<img>` and simple SVG `<image>` wrappers, including relative and URL-encoded paths. Unreferenced images are not appended. Original image quality, EXIF orientation, and white transparency backgrounds follow the CBZ behavior.
- **Reading order**: Follows the EPUB package's spine, not filename order. Non-linear items and navigation documents are excluded from comic pages. Pair numbers count images in that reading order, including the cover if it is in the spine. Right-to-left books use their declared reading direction for edge matching and pair placement; `--reading-direction ltr` or `rtl` overrides it for comics.
- **Text and mixed-content books**: Uses PyMuPDF's EPUB renderer to reflow the complete book into searchable portrait pages, including illustrations, headings, and supported styling. Defaults to A4 and an 11-point base font; `--page-size` accepts `A4` or `LETTER`, and `--font-size` accepts 6-48 points. Publisher CSS can override the base font size. Metadata, available chapter outlines, and external URI links are copied. Internal link fidelity and complex CSS/fixed layouts depend on the renderer; exact reproduction of every EPUB layout is not guaranteed.
- **Mode overrides**: `--mode text` forces full-book rendering. `--mode comic` requires image-only page documents and errors if it would discard text or complex artwork. Text/mixed-content mode does not join spreads or rasterize the text; explicit `--spreads` is rejected in that mode. Automatic comic detection remains a heuristic, with the same limitations and overrides as the CBZ converter.
- **Safety**: Archive paths are never used as extraction destinations. Invalid resources or conversion failures leave an existing output intact. The output directory must already exist. DRM-protected content is not supported.
- **Dependencies**: `Pillow`, `reportlab`, and `PyMuPDF>=1.24.9`, included in `requirements.txt`. Install with `pip install -r requirements.txt`.
- **Format references**: [EPUB reading order](https://www.w3.org/TR/epub-33/) and [PyMuPDF document conversion](https://pymupdf.readthedocs.io/en/latest/document.html).

### 8. `convert_pdf_to_pdf.py`
Reformats an existing comic PDF using the same spread detection and layout as the CBZ and EPUB comic converters.
- **Usage**:
  - `python converters/convert_pdf_to_pdf.py "comic.pdf"` (creates `comic-converted.pdf` beside the source)
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" -o "reading copy.pdf"`
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" --spreads "2-3,12-13"`
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" --no-auto-spreads`
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" --spread-threshold 0.05`
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" --reading-direction rtl`
  - `python converters/convert_pdf_to_pdf.py "comic.pdf" --check-spreads` (report detected pairs without writing a PDF)
  - Add `--overwrite` to replace an existing output PDF; the source PDF cannot be replaced.
- **Layout**: Uses PDF page order, including covers and blank pages. Pair numbers are 1-based PDF positions, not printed page labels. Each full visible page retains its existing crop and orientation, scaled proportionally and centered on portrait paper. Landscape pages use their original paper dimensions swapped; square pages remain square. Joined halves share a common displayed height on a landscape page (width greater than height) sized from the first source page's dimensions. No new cropping or splitting is applied.
- **Quality**: Small previews are rendered only for automatic edge matching. The output reuses PDF text, vectors, and original images without rasterizing pages or recompressing images. Searchable text stays searchable. Basic metadata and internal page bookmarks are copied, with bookmarks mapped to joined pages.
- **Detection**: Uses the same visual heuristic and overrides as CBZ/EPUB, with left-to-right pairing by default. Existing gutters and margins can prevent detection; review the reported pairs or specify them explicitly. `--check-spreads` runs detection alone without writing a PDF. `--reading-direction rtl` reverses placement within pairs and checks the corresponding edges without reversing the book's page order.
- **Reading-copy scope**: Visible annotation appearances become static page artwork. Interactive forms and password-locked PDFs are rejected. Links, attachments, page labels, layers, signatures, and other interactive/document-level features are not preserved. This is a comic layout converter, not a general PDF archival copier.
- **Safety**: Conversion failures leave an existing output intact. The output directory must already exist. The input file is never modified.
- **Dependencies**: Uses the existing `Pillow`, `reportlab`, and `PyMuPDF>=1.24.9` requirements. PDF page reuse follows [PyMuPDF's page placement API](https://pymupdf.readthedocs.io/en/latest/page.html#Page.show_pdf_page).

## Comic EPUB Converter

`converters/convert_comic_to_epub.py` creates a [fixed-layout EPUB 3](https://www.w3.org/TR/epub-33/#sec-fixed-layouts) from a CBZ or comic PDF. By default it compares adjacent portrait pages and joins matching halves into one landscape page. Existing wide spreads stay intact. The first output page serves as the cover.

```bash
python3 converters/convert_comic_to_epub.py "comic.cbz"
python3 converters/convert_comic_to_epub.py "comic.pdf" -o "comic from PDF.epub"
python3 converters/convert_comic_to_epub.py "comic.cbz" --check-spreads
python3 converters/convert_comic_to_epub.py "comic.pdf" --spreads "2-3,12-13"
python3 converters/convert_comic_to_epub.py "comic.cbz" --no-auto-spreads
python3 converters/convert_comic_to_epub.py "manga.cbz" --reading-direction rtl --title "Volume 1"
python3 converters/convert_comic_to_epub.py "large.pdf" --pdf-long-edge 1800
```

- **Preview** detected pairs with `--check-spreads` without writing an EPUB. Similar artwork can produce false matches, and gutters can hide real spreads. Lower `--spread-threshold` from its default of 0.08 for stricter matching.
- **Overrides** apply to either format. Use `--spreads` to join only the listed adjacent, non-overlapping pairs. Count from 1 in source order, including the cover. Use `--no-auto-spreads` to keep every page separate.
- **Layout** scales both halves proportionally to the taller height and places them side by side without cropping. With `--reading-direction rtl`, the first half goes on the right and detection compares the corresponding edges. The book's page order stays the same.
- **CBZ** files use natural image order (page 2 before page 10). Unpaired, compatible JPEG and PNG images are copied without recompression. Joined spreads, other formats and images that need orientation correction become PNGs. Only the first frame is used.
- **PDF** pages become JPEGs with a 2400-pixel long edge by default. Lower `--pdf-long-edge` for smaller files or raise it for finer detail. The visible crop and rotation are preserved. Text becomes part of the image, and links and other interactive features are lost. Password-locked PDFs and forms are unsupported.
- **PDF resolution** applies to each source page. A joined spread can be wider than `--pdf-long-edge`.
- **Reading order and title** default to left-to-right and the PDF title or filename.
- **Output** defaults to a sibling file with the same stem and an `.epub` extension. Use `-o` for a distinct name if the CBZ and PDF share a filename. Existing EPUBs are protected unless you pass `--overwrite`. The converter uses the existing project dependencies.

## Image Converters

Also located in the `converters/` directory, these scripts convert between image formats.

### 1. `convert_heic_to_png.py`
Converts HEIC/HEIF images (such as iPhone photos) to lossless `.png` files.
- **Usage**:
  - `python converters/convert_heic_to_png.py` (converts all `.heic`/`.heif` files in the current directory)
  - `python converters/convert_heic_to_png.py <filename>.heic` (creates `<filename>.png` beside the source)
  - `python converters/convert_heic_to_png.py <filename>.heic -o "output.png"` (single file only)
  - `python converters/convert_heic_to_png.py "/path/to/photos"` (converts a specific folder; subfolders are not included)
  - Add `--overwrite` to replace existing PNG files; otherwise existing outputs are left alone and reported as errors.
- **Behavior**: Extensions are matched case-insensitively. Only the primary image is converted, and transparency is preserved. Rotation stored in the HEIF container is applied. Conversion failures leave existing outputs intact and exit with status 1.
- **Dependencies**: Requires `Pillow` and `pillow-heif` (both in `requirements.txt`).

## Article Extractor

`articles/extract_articles.py` downloads web pages, isolates the readable article body,
keeps inline article images, and writes Markdown, PDF, or both. It accepts direct URLs
and `.txt`, `.md`, or `.markdown` files containing bare URLs or Markdown links.

- **One URL to Markdown**:
  ```bash
  python articles/extract_articles.py "https://example.com/article"
  ```
- **A URL-list file to individual PDFs**:
  ```bash
  python articles/extract_articles.py urls.txt --format pdf --page-size LEGAL --scale 90
  ```
- **Use custom PDF dimensions in inches**:
  ```bash
  python articles/extract_articles.py urls.txt --format pdf --page-size 6.5x9
  ```
- **Set uniform margins with a larger inside/left margin**:
  ```bash
  python articles/extract_articles.py urls.txt --format pdf \
    --margin 0.5 --margin-left 0.75
  ```
- **Several inputs into one Markdown file and one PDF**:
  ```bash
  python articles/extract_articles.py \
    "https://example.com/one" reading-list.md \
    --format both \
    --combine reading-pack
  ```
- **Choose an output directory**:
  ```bash
  python articles/extract_articles.py urls.txt \
    --format markdown \
    --output-dir saved-articles
  ```
- **Keep web image links in Markdown instead of downloading image files**:
  ```bash
  python articles/extract_articles.py urls.txt --remote-images
  ```

Markdown defaults to `output/articles/`, with downloaded images in a neighboring
`<article>_assets/` folder. PDFs default to `output/pdf/` and embed the images in the
document. If a Markdown image cannot be downloaded, its original remote URL is retained;
`--remote-images` uses remote URLs for all Markdown images. If a PDF image cannot be
embedded, the PDF includes a clickable source link in its place. Use `--no-images` for
text-only output. The extractor also recovers lazy-loaded image URLs stored in embedded
JSON page data when the readable HTML contains only placeholders. It works on server-rendered
article HTML; pages that require JavaScript execution, authentication, or anti-bot
challenges may need a browser-based workflow instead.

Extraction prefers a single publisher-marked `articleBody` when available, otherwise
uses readability with recovery for truncated articles. Marked navigation, sidebars,
topic lists, sharing controls, and promotional blocks are removed before recovery.
Article paragraphs, section headings, inline links, figures, and captions are retained;
the title and available source metadata remain above the body. Unmarked page furniture
may still require additional site-specific cleanup.

PDF output defaults to Letter size. Use `--page-size` with `LETTER`, `HALF_LETTER`,
`LEGAL`, `GOV_LETTER`, `GOV_LEGAL`, `JUNIOR_LEGAL`, `TABLOID`, `LEDGER`,
`EXECUTIVE`, `A0` through `A7`, or `B0` through `B7`. Values are case-insensitive,
so `--page-size b5` is valid. For a custom size, pass width first and height
second in inches, such as `--page-size 6.5x9` or `--page-size "6.5 in x 9 in"`.
Each custom dimension must be from 2 to 200 inches. Use `--scale PERCENT` (also
`--zoom` or `--zoom-scale`) to size PDF content from 25% to 200%; the paper
dimensions do not change. Use `--margin INCHES` to set all four PDF margins.
`--margin-top`, `--margin-right`, `--margin-bottom`, and `--margin-left` can
override individual sides. If no margin options are supplied, the existing
defaults remain in effect: 0.70 inches on top and 0.72 inches on the other sides.
The page-number footer is omitted when the bottom margin is below 0.5 inches so
it cannot overlap the article content.

## Requirements

The utility scripts use the packages listed in `requirements.txt`. You can install them using:
```bash
pip install -r requirements.txt
```

Note: `convert_docx_to_pdf.py` supports `--engine auto`, `--engine libreoffice`, and `--engine word`. The default is `auto`, which prefers LibreOffice and falls back to Microsoft Word on macOS.

## Calendar Sync

Located in the `calendars/` directory, these scripts help move calendar data between services.

### 1. `sync_outlook_ics_to_google.py`
Downloads an Outlook `.ics` calendar feed and syncs it into a Google Calendar.

- **Usage**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py --calendar-id "primary"
  ```
  By default, the script reads the Outlook ICS URL from `calendars/ics.txt`.
- **Dry run**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py \
    --calendar-id "primary" \
    --dry-run
  ```
- **Override the default ICS URL**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py \
    --ics-url "https://outlook.office365.com/owa/calendar/..."
  ```
- **Use a different fallback timezone**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py --time-zone "America/Chicago"
  ```
- **Authorize Google only, without syncing**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py --auth-only
  ```
- **Delete events removed from Outlook**:
  ```bash
  python calendars/sync_outlook_ics_to_google.py \
    --calendar-id "primary" \
    --delete-missing
  ```
- **Google setup**:
  1. Create an OAuth desktop client in Google Cloud with the Google Calendar API enabled.
  2. Download the OAuth client file as `credentials.json` in this repo, or pass it with `--credentials`.
  3. Run the script once interactively. It opens a browser for Google consent and stores `token.json`.

The sync is one-way from Outlook to Google. It uses each Outlook event's iCalendar UID to avoid duplicate Google events on repeated runs. If a UID already belongs to a Google event that this sync did not create, that event is reported and skipped so it cannot block the rest of the feed or overwrite an invitation owned by someone else. Recurring event rules are copied, but standalone recurrence exceptions are skipped with a warning because they need manual review. The default `calendars/ics.txt` file is ignored by git because it contains a private calendar URL. If Outlook exports events without timezone data, or uses a Windows timezone name such as `Eastern Standard Time`, the script uses `America/New_York` unless you pass `--time-zone`.
