import io
import json
import threading
import unittest
import zipfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from frameflow.webapp import create_server


def make_upload() -> bytes:
    image = Image.new("RGB", (2, 2), "blue")
    output = io.BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


def identity_cube() -> str:
    entries = [
        f"{red} {green} {blue}"
        for blue in (0, 1)
        for green in (0, 1)
        for red in (0, 1)
    ]
    return "LUT_3D_SIZE 2\n" + "\n".join(entries)


def multipart(
    fields: list[tuple[str, str]], uploads: list[tuple[str, bytes]]
) -> tuple[str, bytes]:
    boundary = "frameflow-test-boundary"
    body = bytearray()
    for name, value in fields:
        body.extend(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
        )
    for filename, content in uploads:
        body.extend(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{filename}\"\r\n"
            "Content-Type: image/png\r\n\r\n".encode()
        )
        body.extend(content)
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", bytes(body)


class WebAppTests(unittest.TestCase):
    def test_serves_packaged_app_on_loopback_with_security_headers(self) -> None:
        server = create_server()
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            with urlopen(f"{url}/", timeout=2) as response:
                page = response.read().decode()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertIn("Content-Security-Policy", response.headers)
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")
            self.assertIn("Choose a photo folder", page)

            request = Request(f"{url}/", headers={"Host": "photos.example"})
            with self.assertRaises(HTTPError) as forbidden:
                urlopen(request, timeout=2)
            self.assertEqual(forbidden.exception.code, 403)

            with urlopen(f"{url}/health", timeout=2) as response:
                self.assertEqual(response.read(), b'{"status": "ok", "application": "FrameFlow"}')

            with urlopen(f"{url}/api/formats", timeout=2) as response:
                formats = response.read().decode()
                self.assertIn("JPEG", formats)
                self.assertIn("PNG", formats)

            with self.assertRaises(HTTPError) as error:
                urlopen(f"{url}/not-found", timeout=2)
            self.assertEqual(error.exception.code, 404)
            self.assertEqual(server.server_address[0], "127.0.0.1")
        finally:
            server.shutdown()
            worker.join(timeout=2)
            server.server_close()
            self.assertFalse(worker.is_alive())

    def test_converts_upload_and_returns_safe_zip_with_report(self) -> None:
        server = create_server()
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            content_type, body = multipart(
                [("format", "JPEG"), ("quality", "88")],
                [("Vacation/portrait.png", make_upload())],
            )
            request = Request(
                f"{url}/api/convert",
                data=body,
                headers={"Content-Type": content_type, "Origin": url},
            )
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.headers["Content-Type"], "application/zip")
                with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
                    self.assertIn("portrait.jpg", archive.namelist())
                    self.assertIn("conversion-report.json", archive.namelist())
                    with Image.open(archive.open("portrait.jpg")) as converted:
                        self.assertEqual(converted.format, "JPEG")
        finally:
            server.shutdown()
            worker.join(timeout=2)
            server.server_close()
            self.assertFalse(worker.is_alive())

    def test_rejects_cross_origin_conversion_requests(self) -> None:
        server = create_server()
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            content_type, body = multipart(
                [("format", "JPEG"), ("quality", "88")],
                [("portrait.png", make_upload())],
            )
            request = Request(
                f"{url}/api/convert",
                data=body,
                headers={
                    "Content-Type": content_type,
                    "Origin": "http://localhost:9999",
                },
            )
            with self.assertRaises(HTTPError) as error:
                urlopen(request, timeout=2)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            worker.join(timeout=2)
            server.server_close()

    def test_preset_preview_returns_the_processed_image(self) -> None:
        server = create_server()
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            content_type, body = multipart(
                [("preset", identity_cube())],
                [("Vacation/portrait.png", make_upload())],
            )
            request = Request(
                f"{url}/api/preset-preview",
                data=body,
                headers={"Content-Type": content_type, "Origin": url},
            )
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.headers["Content-Type"], "image/png")
                with Image.open(io.BytesIO(response.read())) as preview:
                    self.assertEqual(preview.getpixel((0, 0)), (0, 0, 255))
        finally:
            server.shutdown()
            worker.join(timeout=2)
            server.server_close()
            self.assertFalse(worker.is_alive())

    def test_preset_export_returns_finished_photos_in_a_zip(self) -> None:
        server = create_server()
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            content_type, body = multipart(
                [
                    ("preset", identity_cube()),
                    ("format", "PNG"),
                    ("quality", "88"),
                ],
                [
                    ("Vacation/portrait.png", make_upload()),
                    ("Vacation/broken.jpg", b"not an image"),
                ],
            )
            request = Request(
                f"{url}/api/preset-export",
                data=body,
                headers={"Content-Type": content_type, "Origin": url},
            )
            with urlopen(request, timeout=3) as response:
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    'attachment; filename="frameflow-preset-photos.zip"',
                )
                with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
                    self.assertIn("portrait.png", archive.namelist())
                    self.assertIn("conversion-report.json", archive.namelist())
                    report = json.loads(archive.read("conversion-report.json"))
                    self.assertEqual(len(report["converted"]), 1)
                    self.assertEqual(report["failed"][0]["source"], "Vacation/broken.jpg")
                    with Image.open(archive.open("portrait.png")) as finished:
                        self.assertEqual(finished.getpixel((0, 0)), (0, 0, 255))
        finally:
            server.shutdown()
            worker.join(timeout=2)
            server.server_close()
            self.assertFalse(worker.is_alive())

    def test_rejects_invalid_port(self) -> None:
        for port in (-1, 65536):
            with self.subTest(port=port), self.assertRaises(ValueError):
                create_server(port)


if __name__ == "__main__":
    unittest.main()
