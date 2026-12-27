"""Non-destructive discovery of image files."""

import os
from dataclasses import dataclass
from pathlib import Path

IMAGE_EXTENSIONS = frozenset(
    {
        ".arw",
        ".avif",
        ".bmp",
        ".blp",
        ".cr2",
        ".cr3",
        ".dib",
        ".dng",
        ".dds",
        ".gif",
        ".heic",
        ".ico",
        ".j2k",
        ".jfi",
        ".jfif",
        ".jif",
        ".jpc",
        ".jp2",
        ".jpf",
        ".jpm",
        ".jpx",
        ".jpe",
        ".jpeg",
        ".jpg",
        ".nef",
        ".orf",
        ".pcx",
        ".pef",
        ".pgm",
        ".pnm",
        ".png",
        ".ppm",
        ".qoi",
        ".raf",
        ".rw2",
        ".srw",
        ".tga",
        ".tif",
        ".tiff",
        ".webp",
        ".psd",
        ".xbm",
        ".xpm",
    }
)


@dataclass(frozen=True)
class ImageFile:
    path: Path
    size_bytes: int
    modified_at_ns: int


def scan_folder(folder: Path) -> list[ImageFile]:
    """Return supported image files below a folder without modifying them."""
    folder = Path(folder).expanduser()
    if not folder.exists():
        raise FileNotFoundError(f"Folder does not exist: {folder}")
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")

    folder = folder.resolve()
    images: list[ImageFile] = []

    def raise_walk_error(error: OSError) -> None:
        raise error

    for current, directories, filenames in os.walk(
        folder, followlinks=False, onerror=raise_walk_error
    ):
        current_path = Path(current)
        directories[:] = sorted(
            name
            for name in directories
            if not (current_path / name).is_symlink()
        )
        for filename in filenames:
            path = current_path / filename
            if path.suffix.lower() not in IMAGE_EXTENSIONS or path.is_symlink():
                continue
            if not path.is_file():
                continue
            image_stat = path.stat()
            images.append(
                ImageFile(
                    path=path,
                    size_bytes=image_stat.st_size,
                    modified_at_ns=image_stat.st_mtime_ns,
                )
            )

    return sorted(images, key=lambda image: str(image.path).casefold())
