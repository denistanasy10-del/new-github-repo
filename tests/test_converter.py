import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from frameflow.converter import (
    ConversionError,
    apply_conversion_plan,
    available_output_formats,
    convert_image,
    plan_conversion,
)


def make_png(mode: str = "RGBA") -> bytes:
    image = Image.new(mode, (4, 4), (255, 0, 0, 96) if mode == "RGBA" else "red")
    output = io.BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


class ConverterTests(unittest.TestCase):
    def test_lists_available_encoders_from_the_installed_pillow_build(self) -> None:
        formats = available_output_formats()

        self.assertIn("JPEG", {item["name"] for item in formats})
        self.assertTrue(all(item["extension"] for item in formats))

    def test_converts_alpha_image_to_jpeg_with_safe_white_background(self) -> None:
        converted = convert_image(make_png(), "JPEG", quality=90)

        with Image.open(io.BytesIO(converted)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.mode, "RGB")
            red, green, blue = image.getpixel((0, 0))
            self.assertEqual(red, 255)
            self.assertLessEqual(abs(green - 159), 2)
            self.assertLessEqual(abs(blue - 159), 2)

    def test_every_advertised_encoder_converts_a_sample_image(self) -> None:
        sample = make_png()

        for codec in available_output_formats():
            with self.subTest(format=codec["name"]):
                converted = convert_image(sample, codec["name"])
                with Image.open(io.BytesIO(converted)) as result:
                    self.assertEqual(result.format, codec["name"])

    def test_preserves_transparency_when_target_supports_it(self) -> None:
        converted = convert_image(make_png(), "PNG")

        with Image.open(io.BytesIO(converted)) as image:
            self.assertEqual(image.mode, "RGBA")
            self.assertEqual(image.getpixel((0, 0))[3], 96)

    def test_rejects_unknown_corrupt_and_empty_images(self) -> None:
        for content in (b"", b"not an image"):
            with self.subTest(content=content), self.assertRaises(ConversionError):
                convert_image(content, "JPEG")
        with self.assertRaisesRegex(ConversionError, "not available"):
            convert_image(make_png(), "NOT_A_CODEC")

    def test_plan_is_preview_only_then_converts_and_keeps_original(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            destination = Path(temporary) / "converted"
            source.mkdir()
            original = source / "photo.png"
            original.write_bytes(make_png())

            plan = plan_conversion(source, destination, ["JPEG"])

            self.assertEqual(len(plan), 1)
            self.assertEqual(plan[0].destination.name, "photo.jpg")
            self.assertFalse(destination.exists())
            converted = apply_conversion_plan(plan)

            self.assertEqual(converted, [destination.resolve() / "photo.jpg"])
            self.assertTrue(original.exists())
            with Image.open(converted[0]) as image:
                self.assertEqual(image.format, "JPEG")

    def test_plans_multiple_formats_and_avoids_name_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            destination = Path(temporary) / "converted"
            source.mkdir()
            (source / "photo.png").write_bytes(make_png())
            (source / "photo.jpg").write_bytes(convert_image(make_png(), "JPEG"))

            plan = plan_conversion(source, destination, ["JPEG", "PNG"])

            self.assertEqual(len(plan), 4)
            destinations = [item.destination for item in plan]
            self.assertEqual(len({str(path).casefold() for path in destinations}), 4)
            self.assertIn("photo (2).jpg", {path.name for path in destinations})

    def test_rejects_nested_directories_and_duplicate_formats(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            source.mkdir()
            with self.assertRaisesRegex(ValueError, "must not contain each other"):
                plan_conversion(source, source / "converted", ["JPEG"])
            with self.assertRaisesRegex(ValueError, "must not be repeated"):
                plan_conversion(source, Path(temporary) / "output", ["JPEG", "JPEG"])


if __name__ == "__main__":
    unittest.main()
