"""Convert a Markdown file or a directory of Markdown files to Word documents."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pypandoc


EXTENSIONS = {".md", ".markdown"}


def convert_md_to_docx(source, output=None, overwrite=False):
    source = Path(source)
    target = Path(output) if output else source.with_suffix(".docx")
    if source.suffix.lower() not in EXTENSIONS or not source.is_file():
        raise ValueError(f"Expected a Markdown file: {source}")
    if target.suffix.lower() != ".docx":
        raise ValueError("Output must end in .docx")
    if target.exists() and not overwrite:
        raise FileExistsError(f"{target} exists. Use --overwrite to replace it.")

    # Keep the previous document intact if Pandoc fails.
    with TemporaryDirectory(dir=target.parent) as folder:
        draft = Path(folder) / "document.docx"
        pypandoc.convert_text(
            source.read_text(encoding="utf-8-sig"),
            to="docx",
            format="gfm",
            outputfile=str(draft),
            extra_args=[f"--resource-path={source.absolute().parent}"],
        )
        if overwrite:
            draft.replace(target)
        else:
            # Publish only if another process hasn't created the file meanwhile.
            target.hardlink_to(draft)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=Path("."),
                        help="Markdown file or directory (default: current directory)")
    parser.add_argument("-o", "--output", type=Path, help="Output .docx for one file")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing documents")
    args = parser.parse_args(argv)

    failed = False
    try:
        if args.path.is_dir():
            if args.output:
                parser.error("--output requires a single file")
            files = sorted(p for p in args.path.iterdir()
                           if p.suffix.lower() in EXTENSIONS and p.is_file())
            if not files:
                print("No Markdown files found.")
        else:
            files = [args.path]
    except OSError as exc:
        parser.exit(1, f"Error: {exc}\n")

    for source in files:
        try:
            target = convert_md_to_docx(source, args.output, args.overwrite)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Error converting {source}: {exc}", file=sys.stderr)
            failed = True
        else:
            print(f"Converted: {source} -> {target}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
