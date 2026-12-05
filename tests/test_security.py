import os
import unittest
from unittest.mock import patch

from flask import Flask

from scanner.ffprobe_client import probe_file
from security import configure_security


class TestRequestSecurity(unittest.TestCase):
    def make_client(self, *, bind_host="127.0.0.1", trusted_hosts=(), password=None):
        app = Flask(__name__)
        configure_security(
            app, bind_host=bind_host, trusted_hosts=trusted_hosts, password=password
        )

        @app.get("/")
        def index():
            return "Framekeeper"

        @app.post("/api/example")
        def update():
            return {"ok": True}

        return app.test_client()

    def test_local_ui_and_same_origin_json_calls(self):
        client = self.make_client()
        self.assertEqual(client.get("/").status_code, 200)
        response = client.post("/api/example", json={}, headers={"X-Framekeeper-Request": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])

    def test_json_updates_require_the_client_header(self):
        client = self.make_client()
        self.assertEqual(client.post("/api/example", json={}).status_code, 403)
        self.assertEqual(
            client.post("/api/example", data={}, headers={"X-Framekeeper-Request": "1"}).status_code,
            403,
        )

    def test_nonlocal_setup_requires_password(self):
        with self.assertRaises(RuntimeError):
            self.make_client(bind_host="0.0.0.0")
        with self.assertRaises(RuntimeError):
            self.make_client(trusted_hosts=("media.example.test",))

    def test_host_allowlist(self):
        client = self.make_client()
        self.assertEqual(client.get("/", base_url="http://127.0.0.1:5115").status_code, 200)
        self.assertEqual(client.get("/", base_url="http://[::1]:5115").status_code, 200)
        self.assertEqual(client.get("/", base_url="http://other.example.test").status_code, 400)

    def test_remote_clients_require_password(self):
        client = self.make_client()
        self.assertEqual(
            client.get("/", environ_overrides={"REMOTE_ADDR": "192.0.2.10"}).status_code, 403
        )
        client = self.make_client(
            trusted_hosts=("media.example.test",), password="a test password é"
        )
        options = {
            "base_url": "https://media.example.test",
            "environ_overrides": {"REMOTE_ADDR": "192.0.2.10"},
        }
        self.assertEqual(client.get("/", **options).status_code, 401)
        self.assertEqual(client.get("/", auth=("framekeeper", "wrong"), **options).status_code, 401)
        self.assertEqual(
            client.get("/", auth=("framekeeper", "a test password é"), **options).status_code,
            200,
        )


class TestFFprobe(unittest.TestCase):
    @patch("scanner.ffprobe_client.subprocess.run")
    def test_scanner_uses_absolute_file_path_and_file_protocol(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "{}"
        result = probe_file("sample.mkv")
        self.assertIsNone(result.probe_error)
        self.assertEqual(run.call_args.args[0][-3:], [
            "-protocol_whitelist", "file", os.path.abspath("sample.mkv")
        ])
