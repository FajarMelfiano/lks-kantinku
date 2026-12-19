"""Local stand-in for the REST API Gateway (development only, never deployed).

Maps the REST routes to the Lambda handlers with API Gateway proxy events.
Cognito is simulated with two request headers:
    X-Local-User:   e-mail of the caller          (default student@kantinku.local)
    X-Local-Groups: comma separated Cognito groups (e.g. kitchen)

    pip install -r requirements-dev.txt
    export DB_HOST=localhost DB_NAME=kantindb DB_USER=kantinadmin DB_PASSWORD=KantinKu-Jatim27!
    python local/server.py            # http://localhost:8000
"""
import importlib.util
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lambda", "common"))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.lambda_handler


MENU = load("menu_api", "lambda/menu-api/app.py")
ORDER = load("order_api", "lambda/order-api/app.py")

# (method, resource template, handler, needs auth)
ROUTES = [
    ("GET", "/health", MENU, False),
    ("GET", "/menus", MENU, False),
    ("POST", "/menus", MENU, True),
    ("GET", "/menus/{id}", MENU, False),
    ("PUT", "/menus/{id}/stock", MENU, True),
    ("GET", "/orders", ORDER, True),
    ("POST", "/orders", ORDER, True),
    ("GET", "/orders/{id}", ORDER, True),
    ("PATCH", "/orders/{id}/status", ORDER, True),
]


def match(method, path):
    for m, tpl, handler, auth in ROUTES:
        if m != method:
            continue
        pattern = "^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", tpl) + "$"
        found = re.match(pattern, path)
        if found:
            return tpl, handler, auth, found.groupdict()
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, headers=None):
        self.send_response(status)
        for k, v in (headers or {"Content-Type": "application/json"}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode() if isinstance(body, str) else body)

    def _dispatch(self, method):
        url = urlparse(self.path)
        if method == "OPTIONS":
            return self._send(200, "{}", {"Access-Control-Allow-Origin": "*",
                                          "Access-Control-Allow-Headers": "*",
                                          "Access-Control-Allow-Methods": "*"})
        found = match(method, url.path)
        if not found:
            return self._send(404, json.dumps({"message": "Missing Authentication Token"}))
        resource, handler, auth, params = found
        length = int(self.headers.get("Content-Length") or 0)
        event = {
            "httpMethod": method,
            "resource": resource,
            "path": url.path,
            "pathParameters": params or None,
            "queryStringParameters": dict(parse_qsl(url.query)) or None,
            "headers": dict(self.headers),
            "body": self.rfile.read(length).decode() if length else None,
            "requestContext": {},
        }
        if auth:
            groups = self.headers.get("X-Local-Groups", "")
            event["requestContext"]["authorizer"] = {"claims": {
                "email": self.headers.get("X-Local-User", "student@kantinku.local"),
                "cognito:groups": groups,
            }}
        result = handler(event, None)
        self._send(result["statusCode"], result["body"], result.get("headers"))

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_OPTIONS(self):
        self._dispatch("OPTIONS")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"local REST API on http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
