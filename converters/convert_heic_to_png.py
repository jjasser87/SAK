"""Convert HEIC/HEIF images to PNG."""

import argparse
import os
from pathlib import Path
import tempfile

from PIL import Image
from pillow_heif import register_heif_opener

register_heif_opener()

HEIC_EXTENSIONS = {".heic", ".heif"}


def convert_heic_to_png(heic_path, output=None, overwrite=False):
    """Convert one HEIC/HEIF file to PNG and return the output path.

    Rotation stored in the HEIF container is applied by the decoder and
    transparency is preserved. Only the primary image is converted. The PNG is built beside the destination, so a failed
    conversion never leaves a partial file or replaces an existing output.
    """
    heic_path = Path(heic_path).expanduser()
    if heic_path.suffix.lower() not in HEIC_EXTENSIONS:
        raise ValueError(f"Not a HEIC/HEIF file: {heic_path}")
    if not heic_path.is_file():
        raise ValueError(f"Not a file: {heic_path}")
    output = (
        Path(output).expanduser().absolute()
        if output is not None
        else heic_path.absolute().with_suffix(".png")
    )
    if output.suffix.lower() != ".png":
        raise ValueError("The output filename must end in .png.")
    if output.exists() and not overwrite:
        raise FileExistsError(f"Output already exists: {output}. Use --overwrite to replace it.")

    with tempfile.NamedTemporaryFile(
        dir=output.parent, prefix=f".{output.stem}-", suffix=".png", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        try:
            with Image.open(heic_path) as source:
                source.save(temporary_path, "PNG")
        except Exception as exc:
            raise ValueError(f"Could not convert {heic_path}: {exc}") from exc
        if overwrite:
            os.replace(temporary_path, output)
        else:
            # Unlike replace(), link() also refuses a destination created while
            # the image was being processed.
            os.link(temporary_path, output)
    finally:
        temporary_path.unlink(missing_ok=True)
    return output


def convert_heics_in_directory(directory=".", overwrite=False):
    """Convert every .heic/.heif file in a directory; return (converted, failed)."""
    directory = Path(directory)
    files = sorted(
        (f for f in directory.iterdir() if f.is_file() and f.suffix.lower() in HEIC_EXTENSIONS),
        key=lambda f: f.name.casefold(),
    )
    if not files:
        print(f"No HEIC files found in {directory}.")
        return 0, 0

    converted = failed = 0
    for heic_file in files:
        try:
            output = convert_heic_to_png(heic_file, overwrite=overwrite)
        except (OSError, ValueError) as exc:
            print(f"Error converting {heic_file}: {exc}")
            failed += 1
        else:
            print(f"Converted: {heic_file} -> {output}")
            converted += 1
    return converted, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Path to a HEIC/HEIF file or a directory (defaults to current directory).",
    )
    parser.add_argument(
        "-o", "--output", help="Output PNG (single file only; default: beside the source)."
    )
    parser.add_argument(
        "--overwrite", action="store_true", help="Replace existing PNG files."
    )
    args = parser.parse_args()

    path = Path(args.path)
    if path.is_file():
        try:
            output = convert_heic_to_png(path, args.output, args.overwrite)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Error: {exc}\n")
        print(f"Converted: {path} -> {output}")
    elif path.is_dir():
        if args.output:
            parser.exit(1, "Error: --output can only be used with a single file.\n")
        _, failed = convert_heics_in_directory(path, args.overwrite)
        if failed:
            parser.exit(1)
    else:
        parser.exit(1, f"Error: {args.path} is not a valid file or directory.\n")


if __name__ == "__main__":
    main()
