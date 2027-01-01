import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from gunwright_mod_manager.domain.errors import RegistryError
from gunwright_mod_manager.application.service import ModManagerService
from gunwright_mod_manager.infrastructure.defaults import DEFAULT_INDEX_URL
from gunwright_mod_manager.infrastructure.registry_source import PACKAGES_NAME


DOCUMENTS = {
    "/packages.json": {"schema_version": 1, "packages": []},
    "/environment.json": {"schema_version": 1, "game": {}, "providers": {}},
    "/diagnosis.json": {"schema_version": 1, "entries": []},
}
REGISTRY_PACKAGE_COUNT = len(DOCUMENTS["/packages.json"]["packages"])


class RegistryHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        payload = DOCUMENTS.get(self.path)
        if payload is None:
            self.send_error(404)
            return
        body = json.dumps(payload).encode("utf-8")
        self.server.requested.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        pass


class RegistrySourceTests(unittest.TestCase):
    def test_loopback_http_registry_is_allowed(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), RegistryHandler)
        server.requested = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory() as temporary:
                service = ModManagerService(Path(temporary))
                registry = service.load_registry(f"http://127.0.0.1:{server.server_port}")
                self.assertEqual(len(registry.packages), REGISTRY_PACKAGE_COUNT)
                self.assertEqual(
                    sorted(server.requested),
                    ["/diagnosis.json", "/environment.json", "/packages.json"],
                    "三份文件分别取回",
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_loading_only_the_package_list_leaves_the_other_documents_out(self):
        """只取包列表：没取的另外两份不该让这次读取失败，它们那几块事实留空。"""
        server = ThreadingHTTPServer(("127.0.0.1", 0), RegistryHandler)
        server.requested = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory() as temporary:
                service = ModManagerService(Path(temporary))
                registry = service.load_registry(
                    f"http://127.0.0.1:{server.server_port}",
                    documents=(PACKAGES_NAME,),
                )
                self.assertEqual(len(registry.packages), REGISTRY_PACKAGE_COUNT)
                self.assertEqual(registry.game_supply, {})
                self.assertEqual(server.requested, ["/packages.json"], "只取包列表这一份")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_invalid_utf8_registry_file_is_reported_as_a_registry_error(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / PACKAGES_NAME).write_bytes(b"\xff\xfe")
            service = ModManagerService(directory / "app")
            with self.assertRaisesRegex(RegistryError, "cannot read registry"):
                service.load_registry(directory)

    def test_non_loopback_http_registry_is_rejected(self):
        with TemporaryDirectory() as temporary:
            service = ModManagerService(Path(temporary))
            with self.assertRaisesRegex(RegistryError, "HTTPS"):
                service.load_registry("http://example.com")

    def test_unconfigured_registry_source_is_reported_before_touching_the_disk(self):
        with TemporaryDirectory() as temporary:
            service = ModManagerService(Path(temporary))
            with self.assertRaisesRegex(RegistryError, "not configured") as caught:
                service.load_registry("")
        self.assertEqual(getattr(caught.exception, "code", ""), "registry_not_configured")

    def test_settings_without_an_index_fall_back_to_the_default_registry(self):
        from gunwright_mod_manager.presentation.api_support import source_from_config

        self.assertEqual(source_from_config({"index_url": ""}), DEFAULT_INDEX_URL)
        self.assertEqual(source_from_config({"index_url": "  "}), DEFAULT_INDEX_URL)
        self.assertEqual(source_from_config({"index_url": " index.json "}), "index.json")
