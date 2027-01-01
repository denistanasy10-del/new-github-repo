"""Serve FrameFlow's local browser interface."""

from __future__ import annotations

import argparse
import json
import re
import tempfile
import webbrowser
import zipfile
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from frameflow.converter import (
    MAX_INPUT_BYTES,
    MAX_OUTPUT_BYTES,
    ConversionError,
    CubePreset,
    available_input_extensions,
    available_output_formats,
    convert_image,
    parse_cube_preset,
)

_HOST = "127.0.0.1"
_MAX_REQUEST_BYTES = MAX_INPUT_BYTES
_MAX_PRESET_REQUEST_BYTES = MAX_INPUT_BYTES + 16 * 1024 * 1024 + 1024 * 1024
_MAX_BATCH_FILES = 100
_MAX_FORMATS = 8
_MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
_QUALITY = re.compile(r"^[0-9]{1,3}$")


class _FrameFlowServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(port: int = 0) -> _FrameFlowServer:
    """Create a loopback-only server for the packaged interface."""
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")

    page = files("frameflow.ui").joinpath("index.html").read_bytes()
    health = json.dumps({"status": "ok", "application": "FrameFlow"}).encode()
    formats = json.dumps(
        {
            "input_extensions": available_input_extensions(),
            "output_formats": available_output_formats(),
            "limits": {
                "input_bytes": MAX_INPUT_BYTES,
                "output_bytes": MAX_OUTPUT_BYTES,
                "pixels": 100_000_000,
            },
        }
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            host = self.headers.get("Host", "").split(":", maxsplit=1)[0].lower()
            if host not in {"127.0.0.1", "localhost"}:
                self._respond(403, b"Forbidden\n", "text/plain; charset=utf-8")
                return

            route = urlsplit(self.path).path
            if route in ("/", "/index.html"):
                self._respond(200, page, "text/html; charset=utf-8")
            elif route == "/health":
                self._respond(200, health, "application/json; charset=utf-8")
            elif route == "/api/formats":
                self._respond(200, formats, "application/json; charset=utf-8")
            else:
                self._respond(404, b"Not found\n", "text/plain; charset=utf-8")

        def do_POST(self) -> None:
            host = self.headers.get("Host", "").split(":", maxsplit=1)[0].lower()
            if host not in {"127.0.0.1", "localhost"}:
                self._json_response(403, {"error": "Forbidden."})
                return
            route = urlsplit(self.path).path
            if route not in {
                "/api/convert",
                "/api/preset-preview",
                "/api/preset-export",
            }:
                self._json_response(404, {"error": "Not found."})
                return
            origin = self.headers.get("Origin")
            if origin:
                parsed_origin = urlsplit(origin)
                if (
                    parsed_origin.scheme != "http"
                    or parsed_origin.hostname not in {"127.0.0.1", "localhost"}
                    or parsed_origin.port != self.server.server_address[1]
                ):
                    self._json_response(403, {"error": "Cross-origin requests are not allowed."})
                    return
            if self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
                self._json_response(403, {"error": "Cross-origin requests are not allowed."})
                return

            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data;"):
                self._json_response(415, {"error": "Expected multipart form data."})
                return
            try:
                content_length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._json_response(411, {"error": "Content-Length is required."})
                return
            max_request_bytes = (
                _MAX_REQUEST_BYTES
                if route == "/api/convert"
                else _MAX_PRESET_REQUEST_BYTES
            )
            if content_length <= 0 or content_length > max_request_bytes:
                self._json_response(413, {"error": "The upload exceeds the allowed request size."})
                return

            body = self.rfile.read(content_length)
            if len(body) != content_length:
                self._json_response(400, {"error": "Incomplete upload."})
                return
            try:
                uploads, fields = _parse_multipart(body, content_type)
                quality_values = fields.get("quality", ["88"])
                quality_text = quality_values[0] if quality_values else ""
                quality = int(quality_text) if _QUALITY.fullmatch(quality_text) else 0
                if route == "/api/convert":
                    self._convert_uploads(
                        uploads, fields.get("format", []), quality
                    )
                else:
                    preset_values = fields.get("preset", [])
                    if len(preset_values) != 1:
                        raise ConversionError("Choose one valid .cube preset.")
                    preset = parse_cube_preset(preset_values[0])
                    if route == "/api/preset-preview":
                        self._preview_preset(uploads, preset)
                    else:
                        requested_formats = fields.get("format", [])
                        if len(requested_formats) != 1:
                            raise ConversionError("Choose one export format.")
                        self._convert_uploads(
                            uploads,
                            requested_formats,
                            quality,
                            preset=preset,
                            archive_name="frameflow-preset-photos.zip",
                        )
            except (ConversionError, ValueError, TypeError) as error:
                self._json_response(400, {"error": str(error)})

        def _convert_uploads(
            self,
            uploads: list[tuple[str, bytes]],
            requested_formats: list[str],
            quality: int,
            preset: CubePreset | None = None,
            archive_name: str = "frameflow-converted.zip",
        ) -> None:
            available = {
                item["name"]: item for item in available_output_formats()
            }
            formats_to_use = list(dict.fromkeys(value.upper() for value in requested_formats))
            if not uploads or len(uploads) > _MAX_BATCH_FILES:
                raise ConversionError("Choose between 1 and 100 images.")
            if not formats_to_use or len(formats_to_use) > _MAX_FORMATS:
                raise ConversionError("Choose between 1 and 8 output formats.")
            unsupported = sorted(set(formats_to_use) - available.keys())
            if unsupported:
                raise ConversionError(
                    f"Unavailable output format(s): {', '.join(unsupported)}."
                )
            if not 1 <= quality <= 100:
                raise ConversionError("Quality must be between 1 and 100.")
            if sum(len(upload) for upload in uploads) > _MAX_REQUEST_BYTES:
                raise ConversionError("Batch upload exceeds the 64 MB limit.")

            used_names: set[str] = set()
            report: dict[str, list[dict[str, str]]] = {"converted": [], "failed": []}
            total_output_bytes = 0
            with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as archive_file:
                with zipfile.ZipFile(
                    archive_file, mode="w", compression=zipfile.ZIP_DEFLATED
                ) as archive:
                    for index, upload in enumerate(uploads):
                        filename = f"Image {index + 1}"
                        try:
                            filename, content = upload
                            if not filename:
                                raise ConversionError("An uploaded image has no filename.")
                            if len(content) > MAX_INPUT_BYTES:
                                raise ConversionError(f"{filename} exceeds the 64 MB input limit.")
                            relative = PurePosixPath(filename.replace("\\", "/"))
                            parts = [component for component in relative.parts if component not in {"", ".", "..", "/"}]
                            if not parts:
                                raise ConversionError("An uploaded image has an invalid filename.")
                            if len(parts) > 1:
                                parts = parts[1:]
                            image_path = PurePosixPath(*parts)
                            for format_name in formats_to_use:
                                output = convert_image(
                                    content, format_name, quality, preset=preset
                                )
                                if total_output_bytes + len(output) > _MAX_ARCHIVE_BYTES:
                                    raise ConversionError(
                                        "Converted batch exceeds the 512 MB archive limit."
                                    )
                                extension = available[format_name]["extension"]
                                output_path = image_path.with_suffix(f".{extension}")
                                output_name = str(output_path)
                                stem = output_path.stem
                                counter = 2
                                while output_name.casefold() in used_names:
                                    output_path = output_path.with_name(
                                        f"{stem} ({counter}).{extension}"
                                    )
                                    output_name = str(output_path)
                                    counter += 1
                                used_names.add(output_name.casefold())
                                archive.writestr(output_name, output)
                                total_output_bytes += len(output)
                                report["converted"].append(
                                    {"source": filename, "file": output_name, "format": format_name}
                                )
                        except (ConversionError, OSError, ValueError) as error:
                            filename = filename if "filename" in locals() else f"Image {index + 1}"
                            report["failed"].append({"source": filename, "error": str(error)})
                    if not report["converted"]:
                        self._json_response(422, {"error": "No images could be converted.", **report})
                        return
                    archive.writestr(
                        "conversion-report.json",
                        json.dumps(report, indent=2).encode("utf-8"),
                    )
                archive_file.seek(0, 2)
                archive_size = archive_file.tell()
                archive_file.seek(0)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header(
                    "Content-Disposition", f'attachment; filename="{archive_name}"'
                )
                self.send_header("Content-Length", str(archive_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                while chunk := archive_file.read(64 * 1024):
                    self.wfile.write(chunk)

        def _preview_preset(
            self, uploads: list[tuple[str, bytes]], preset: CubePreset
        ) -> None:
            if len(uploads) != 1:
                raise ConversionError("Choose one image for the preset preview.")
            filename, content = uploads[0]
            if not filename or len(content) > MAX_INPUT_BYTES:
                raise ConversionError("Choose one image smaller than 64 MB.")
            preview = convert_image(
                content,
                "PNG",
                preset=preset,
                preview_size=(1600, 1200),
            )
            self._respond(200, preview, "image/png")

        def _json_response(self, status: int, payload: dict[str, object]) -> None:
            self._respond(
                status,
                json.dumps(payload).encode(),
                "application/json; charset=utf-8",
            )

        def _respond(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src 'self' blob: data:; "
                "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "connect-src 'self'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    return _FrameFlowServer((_HOST, port), Handler)


def _parse_multipart(
    body: bytes, content_type: str
) -> tuple[list[tuple[str, bytes]], dict[str, list[str]]]:
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
        + body
    )
    if not message.is_multipart():
        raise ConversionError("Malformed image upload.")
    uploads: list[tuple[str, bytes]] = []
    fields: dict[str, list[str]] = {}
    for part in message.iter_parts():
        field_name = part.get_param("name", header="content-disposition")
        if not field_name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if field_name == "photo":
            if filename:
                uploads.append((filename, payload))
        elif field_name in {"format", "quality", "preset"}:
            charset = part.get_content_charset() or "utf-8"
            try:
                value = payload.decode(charset)
            except (LookupError, UnicodeDecodeError) as error:
                raise ConversionError("The uploaded form contains invalid text encoding.") from error
            fields.setdefault(field_name, []).append(value)
    return uploads, fields


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="frameflow app",
        description="Open the local FrameFlow photo library.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Local port to use (default: choose an available port)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the local URL without opening a browser",
    )
    args = parser.parse_args(argv)

    try:
        server = create_server(args.port)
    except ValueError as error:
        parser.error(str(error))

    address = f"http://{_HOST}:{server.server_address[1]}/"
    print(f"FrameFlow is ready at {address}")
    print("Your photos stay in your browser. Press Ctrl+C to stop FrameFlow.")
    if not args.no_browser:
        webbrowser.open(address)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nFrameFlow stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
