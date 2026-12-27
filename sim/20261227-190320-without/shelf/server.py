"""The HTTP server: python3 -m shelf.server."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from shelf import config, routes


def dispatch(method, target, body=None):
    """Find the route for method and target and call it. Return (status, data)."""
    url = urlsplit(target)
    query = dict(parse_qsl(url.query, keep_blank_values=True))
    for route_method, route_path, handler in routes.ROUTES:
        if route_method == method and route_path == url.path:
            return handler(body, query)
    return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(None)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self.send_json(400, {"error": "the body is not JSON"})
            return
        self.answer(body)

    def answer(self, body):
        status, data = dispatch(self.command, self.path, body)
        self.send_json(status, data)

    def send_json(self, status, data):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format, *args):
        pass  # keep the test output quiet


if __name__ == "__main__":
    server = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    print("shelf listens on http://%s:%d" % server.server_address)
    server.serve_forever()
