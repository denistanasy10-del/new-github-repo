import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from frameflow.webapp import create_server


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

            with self.assertRaises(HTTPError) as error:
                urlopen(f"{url}/not-found", timeout=2)
            self.assertEqual(error.exception.code, 404)
            self.assertEqual(server.server_address[0], "127.0.0.1")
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
