"""Safe, local image conversion using the codecs available in Pillow."""

from __future__ import annotations

import io
import os
import tempfile
import warnings
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

from frameflow.scanner import IMAGE_EXTENSIONS, scan_folder

MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_BYTES = 128 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
MAX_CUBE_BYTES = 16 * 1024 * 1024

_OUTPUT_FORMATS = {
    "AVIF": ("avif", "image/avif"),
    "BMP": ("bmp", "image/bmp"),
    "GIF": ("gif", "image/gif"),
    "JPEG": ("jpg", "image/jpeg"),
    "JPEG2000": ("jp2", "image/jp2"),
    "PNG": ("png", "image/png"),
    "QOI": ("qoi", "image/qoi"),
    "TIFF": ("tiff", "image/tiff"),
    "WEBP": ("webp", "image/webp"),
    "TGA": ("tga", "image/x-tga"),
    "PCX": ("pcx", "image/x-pcx"),
    "PPM": ("ppm", "image/x-portable-pixmap"),
}
_ALPHA_FORMATS = {"AVIF", "JPEG2000", "PNG", "QOI", "TIFF", "WEBP"}


class ConversionError(ValueError):
    """Raised when an image cannot be decoded or encoded safely."""


@dataclass(frozen=True)
class CubePreset:
    size: int
    table: tuple[tuple[float, float, float], ...]
    domain_min: tuple[float, float, float]
    domain_max: tuple[float, float, float]


def parse_cube_preset(contents: str) -> CubePreset:
    """Parse a bounded, standard 3D .cube preset."""
    contents = contents.removeprefix("\ufeff")
    if not contents or len(contents.encode("utf-8")) > MAX_CUBE_BYTES:
        raise ConversionError("The .cube preset must be between 1 byte and 16 MB.")

    size: int | None = None
    domain_min = (0.0, 0.0, 0.0)
    domain_max = (1.0, 1.0, 1.0)
    entries: list[tuple[float, float, float]] = []
    for line_number, line in enumerate(contents.splitlines(), start=1):
        tokens = line.partition("#")[0].strip().split()
        if not tokens:
            continue
        directive, *values = tokens
        if directive == "TITLE":
            continue
        if directive == "LUT_1D_SIZE":
            raise ConversionError("Only 3D .cube presets are supported; 1D LUTs are not.")
        if directive == "LUT_3D_SIZE":
            if size is not None or entries or len(values) != 1:
                raise ConversionError(f"Invalid LUT_3D_SIZE on line {line_number}.")
            try:
                size = int(values[0])
            except ValueError as error:
                raise ConversionError(
                    f"Invalid LUT_3D_SIZE on line {line_number}."
                ) from error
            if not 2 <= size <= 65:
                raise ConversionError("The .cube LUT size must be between 2 and 65.")
            continue
        if directive in {"DOMAIN_MIN", "DOMAIN_MAX"}:
            if len(values) != 3:
                raise ConversionError(f"Invalid {directive} on line {line_number}.")
            try:
                domain = tuple(float(value) for value in values)
            except ValueError as error:
                raise ConversionError(
                    f"Invalid {directive} on line {line_number}."
                ) from error
            if not all(isfinite(value) for value in domain):
                raise ConversionError(f"Invalid {directive} on line {line_number}.")
            if directive == "DOMAIN_MIN":
                domain_min = domain
            else:
                domain_max = domain
            continue
        if directive.startswith(("LUT_", "DOMAIN_")):
            raise ConversionError(f"Unsupported .cube directive {directive}.")
        if size is None or len(tokens) != 3:
            raise ConversionError(f"Invalid color entry on line {line_number}.")
        try:
            color = tuple(float(value) for value in tokens)
        except ValueError as error:
            raise ConversionError(
                f"Invalid color entry on line {line_number}."
            ) from error
        if not all(isfinite(value) for value in color):
            raise ConversionError(f"Invalid color entry on line {line_number}.")
        entries.append(tuple(min(1.0, max(0.0, value)) for value in color))
        if len(entries) > size**3:
            raise ConversionError("The .cube preset contains too many color entries.")

    if size is None:
        raise ConversionError("The .cube preset is missing LUT_3D_SIZE.")
    if len(entries) != size**3:
        raise ConversionError(
            f"The .cube preset needs {size**3} color entries; found {len(entries)}."
        )
    if any(
        maximum <= minimum
        for minimum, maximum in zip(domain_min, domain_max, strict=True)
    ):
        raise ConversionError("Each .cube DOMAIN_MAX value must exceed DOMAIN_MIN.")
    return CubePreset(size, tuple(entries), domain_min, domain_max)


def available_output_formats() -> list[dict[str, str]]:
    """Return supported raster encoders actually available in this Pillow build."""
    Image.init()
    return [
        {"name": name, "extension": extension, "mime_type": mime_type}
        for name, (extension, mime_type) in _OUTPUT_FORMATS.items()
        if name in Image.SAVE
    ]


def available_input_extensions() -> list[str]:
    """Return safe raster input extensions registered by this Pillow build."""
    Image.init()
    supported_formats = set(_OUTPUT_FORMATS)
    supported_formats.update({"ICO", "DIB", "DDS", "PSD"})
    extensions = {
        extension.lstrip(".").lower()
        for extension, image_format in Image.registered_extensions().items()
        if image_format in supported_formats
    }
    extensions.update(extension.lstrip(".") for extension in IMAGE_EXTENSIONS)
    return sorted(extensions)


def convert_image(
    content: bytes,
    output_format: str,
    quality: int = 88,
    preset: CubePreset | None = None,
    preview_size: tuple[int, int] | None = None,
) -> bytes:
    """Convert one image, preserving metadata where supported and bounding memory."""
    if not content:
        raise ConversionError("The selected file is empty.")
    if len(content) > MAX_INPUT_BYTES:
        raise ConversionError("The selected file exceeds the 64 MB input limit.")
    if not 1 <= quality <= 100:
        raise ConversionError("Quality must be between 1 and 100.")

    format_name = output_format.upper()
    if format_name not in {item["name"] for item in available_output_formats()}:
        raise ConversionError(f"The {format_name} encoder is not available.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ConversionError("The image exceeds the 100 megapixel limit.")
                source.seek(0)
                source.load()
                image = ImageOps.exif_transpose(source).copy()
                if preview_size:
                    image.thumbnail(preview_size, Image.Resampling.LANCZOS)
                exif = image.getexif().tobytes()
                profile = source.info.get("icc_profile")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ConversionError(
            "This file cannot be decoded by the available image codecs."
        ) from error
    except Image.DecompressionBombWarning as error:
        raise ConversionError("The image exceeds the safe decoding limit.") from error

    if preset:
        transformed = _apply_cube_preset(image, preset)
        image.close()
        image = transformed

    has_alpha = "A" in image.getbands() or (
        image.mode == "P" and "transparency" in image.info
    )
    if format_name not in _ALPHA_FORMATS and has_alpha:
        foreground = image.convert("RGBA")
        background = Image.new("RGBA", foreground.size, (255, 255, 255, 255))
        background.alpha_composite(foreground)
        image = background.convert("RGB")
    elif format_name in {"JPEG", "JPEG2000", "BMP", "GIF", "PCX", "PPM", "TGA"}:
        image = image.convert("RGB")
    elif image.mode not in {"1", "L", "LA", "P", "RGB", "RGBA"}:
        image = image.convert("RGBA" if has_alpha else "RGB")

    output = io.BytesIO()
    options: dict[str, object] = {}
    if format_name in {"AVIF", "JPEG", "WEBP"}:
        options["quality"] = quality
    if format_name == "PNG":
        options["optimize"] = True
    if format_name == "TIFF":
        options["compression"] = "tiff_lzw"
    if exif and format_name in {"AVIF", "JPEG", "PNG", "TIFF", "WEBP"}:
        options["exif"] = exif
    if profile and format_name in {"AVIF", "JPEG", "PNG", "TIFF", "WEBP"}:
        options["icc_profile"] = profile

    try:
        image.save(output, format=format_name, **options)
    except (OSError, ValueError) as error:
        raise ConversionError(
            f"The {format_name} encoder could not convert this image: {error}"
        ) from error
    finally:
        image.close()

    result = output.getvalue()
    if len(result) > MAX_OUTPUT_BYTES:
        raise ConversionError("The converted image exceeds the 128 MB output limit.")
    return result


def _apply_cube_preset(image: Image.Image, preset: CubePreset) -> Image.Image:
    has_alpha = "A" in image.getbands() or (
        image.mode == "P" and "transparency" in image.info
    )
    domain_maps = [
        [
            round(
                min(
                    1.0,
                    max(0.0, (value / 255 - minimum) / (maximum - minimum)),
                )
                * 255
            )
            for value in range(256)
        ]
        for minimum, maximum in zip(preset.domain_min, preset.domain_max, strict=True)
    ]
    mapping = domain_maps[0] + domain_maps[1] + domain_maps[2]
    lut = ImageFilter.Color3DLUT(preset.size, preset.table)
    transformed = Image.new("RGBA" if has_alpha else "RGB", image.size)
    tile_size = 512
    for top in range(0, image.height, tile_size):
        for left in range(0, image.width, tile_size):
            bounds = (
                left,
                top,
                min(left + tile_size, image.width),
                min(top + tile_size, image.height),
            )
            tile = image.crop(bounds)
            alpha = None
            rgb = None
            normalized = None
            result = None
            try:
                if has_alpha:
                    rgba = tile.convert("RGBA")
                    alpha = rgba.getchannel("A")
                    rgba.close()
                rgb = tile.convert("RGB")
                normalized = rgb.point(mapping)
                result = normalized.filter(lut)
                if alpha is not None:
                    result.putalpha(alpha)
                transformed.paste(result, (left, top))
            finally:
                tile.close()
                if alpha is not None:
                    alpha.close()
                if rgb is not None:
                    rgb.close()
                if normalized is not None:
                    normalized.close()
                if result is not None:
                    result.close()
    return transformed


@dataclass(frozen=True)
class PlannedConversion:
    source: Path
    destination: Path
    size_bytes: int
    modified_at_ns: int
    output_format: str


def plan_conversion(
    source: Path,
    destination: Path,
    output_formats: list[str],
) -> list[PlannedConversion]:
    """Plan recursive, non-destructive conversions without writing any files."""
    source = Path(source).expanduser().resolve(strict=True)
    if not source.is_dir():
        raise NotADirectoryError(f"Not a folder: {source}")
    destination = Path(destination).expanduser().resolve()
    if (
        destination == source
        or source in destination.parents
        or destination in source.parents
    ):
        raise ValueError("Source and destination folders must not contain each other.")
    if destination.exists() and not destination.is_dir():
        raise NotADirectoryError(f"Destination is not a folder: {destination}")

    formats = [format_name.upper() for format_name in output_formats]
    available = {item["name"]: item["extension"] for item in available_output_formats()}
    if not formats:
        raise ValueError("Choose at least one output format.")
    if len(formats) != len(set(formats)):
        raise ValueError("Output formats must not be repeated.")
    unsupported = sorted(set(formats) - available.keys())
    if unsupported:
        raise ValueError(f"Unavailable output format(s): {', '.join(unsupported)}.")

    images = scan_folder(source)
    reserved: set[str] = set()
    plan: list[PlannedConversion] = []
    for image in images:
        relative = image.path.relative_to(source)
        for format_name in formats:
            extension = available[format_name]
            target = destination / relative.with_suffix(f".{extension}")
            stem = target.stem
            counter = 2
            while target.exists() or str(target).casefold() in reserved:
                target = target.with_name(f"{stem} ({counter}).{extension}")
                counter += 1
            reserved.add(str(target).casefold())
            plan.append(
                PlannedConversion(
                    source=image.path,
                    destination=target,
                    size_bytes=image.size_bytes,
                    modified_at_ns=image.modified_at_ns,
                    output_format=format_name,
                )
            )
    return plan


def apply_conversion_plan(
    plan: list[PlannedConversion], quality: int = 88
) -> list[Path]:
    """Convert planned images atomically without overwriting or removing originals."""
    if not 1 <= quality <= 100:
        raise ValueError("Quality must be between 1 and 100.")
    copied: list[Path] = []
    try:
        for item in plan:
            item.destination.parent.mkdir(parents=True, exist_ok=True)
            source_stat = item.source.stat()
            _ensure_source_matches(item, source_stat)
            if item.size_bytes > MAX_INPUT_BYTES:
                raise ConversionError(
                    f"{item.source} exceeds the 64 MB input limit."
                )
            content = item.source.read_bytes()
            converted = convert_image(content, item.output_format, quality)
            source_stat = item.source.stat()
            _ensure_source_matches(item, source_stat)
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=".frameflow-", suffix=".tmp", dir=item.destination.parent
            )
            temporary = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "wb") as output:
                    output.write(converted)
                os.link(temporary, item.destination)
            finally:
                temporary.unlink(missing_ok=True)
            copied.append(item.destination)
    except Exception:
        for path in reversed(copied):
            path.unlink(missing_ok=True)
        raise
    return copied


def _ensure_source_matches(item: PlannedConversion, source_stat: os.stat_result) -> None:
    if (
        source_stat.st_size != item.size_bytes
        or source_stat.st_mtime_ns != item.modified_at_ns
    ):
        raise ValueError(f"Image changed since preview: {item.source}")
