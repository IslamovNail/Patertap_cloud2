"""Run the whole site locally without an AWS account.

DynamoDB is emulated in memory by moto, the Lambda handler is called directly.
    pip install -r requirements-dev.txt
    python scripts/local_server.py            # http://127.0.0.1:8000
Optional: set GEMINI_API_KEY in the environment to try the AI assistant locally.
"""
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.dont_write_bytecode = True

import os  # noqa: E402

import boto3  # noqa: E402
from moto import mock_aws  # noqa: E402

_gemini_key = os.environ.get("GEMINI_API_KEY")
import conftest  # noqa: E402  (sets env vars, imports app; it clears GEMINI_API_KEY for tests)

if _gemini_key:
    os.environ["GEMINI_API_KEY"] = _gemini_key

mock = mock_aws()
mock.start()
ddb = boto3.resource("dynamodb", region_name="eu-central-1")
conftest._create_tables(ddb)
for name, rows in (("t-listings", conftest.LISTINGS), ("t-roommates", conftest.ROOMMATES)):
    with ddb.Table(name).batch_writer() as w:
        for row in rows:
            w.put_item(Item=row)
os.environ["AI_IP_HOURLY_LIMIT"] = "1000"
conftest.app.AI_IP_HOURLY_LIMIT = 1000
app = conftest.app
FRONTEND = ROOT / "frontend"


class Handler(BaseHTTPRequestHandler):
    def _api(self, method):
        url = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        event = {
            "rawPath": url.path,
            "queryStringParameters": dict(parse_qsl(url.query)) or None,
            "headers": dict(self.headers),
            "requestContext": {"http": {"method": method, "sourceIp": self.client_address[0]}},
            "body": self.rfile.read(length).decode() if length else None,
        }
        res = app.handler(event)
        body = res["body"].encode()
        self.send_response(res["statusCode"])
        for k, v in res["headers"].items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        path = urlsplit(self.path).path.lstrip("/") or "index.html"
        file = (FRONTEND / path).resolve()
        if FRONTEND not in file.parents or not file.is_file():
            if "." in Path(path).name:  # e.g. config.json does not exist locally -> auth is off
                self.send_response(404)
                self.end_headers()
                return
            file = FRONTEND / "index.html"
        data = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(file.name)[0] or "text/plain") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self._api("POST")

    def do_OPTIONS(self):
        self._api("OPTIONS")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"PaterTap local: http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
