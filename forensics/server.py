"""Serve the desktop review workbench on the IPv4 loopback interface."""

import functools
import json
import re
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .report import text_report
from .store import CaseStore, IntegrityError, MAX_BYTES, ReviewConflict

ASSETS = Path(__file__).parent / "static"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/app.css": ("app.css", "text/css"), "/mark.svg": ("mark.svg", "image/svg+xml")}
CASE_ROUTE = re.compile(r"/api/cases/([a-f0-9]{64})/(workspace|report|reviews|intake)")


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentForensics/0.1"

    def log_message(self, fmt, *args):
        # Never put attacker-controlled filenames, query strings or log contents on the terminal.
        pass

    def send_payload(self, body, mime, status=200, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; img-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def json(self, obj, status=200):
        self.send_payload(json.dumps(obj, ensure_ascii=False, allow_nan=False).encode(), "application/json", status)

    def get_body(self, limit, mime):
        if self.headers.get_content_type() != mime:
            raise RequestError(415, "Unsupported content type.")
        if self.headers.get("Transfer-Encoding"):
            raise RequestError(400, "Send a body with a known length.")
        size = int(self.headers.get("Content-Length", "-1"))
        if size < 1 or size > limit:
            raise RequestError(413, "Empty or oversized request body.")
        body = self.rfile.read(size)
        if len(body) != size:
            raise RequestError(400, "Incomplete upload.")
        return body

    def handle_request(self, verb):
        try:
            self.route(verb)
        except (RequestError, ValueError, UnicodeError, RecursionError) as exc:
            self.json({"error": str(exc) if not isinstance(exc, RecursionError) else "Input nesting is too deep."},
                      getattr(exc, "status", 400))
        except KeyError:
            self.json({"error": "Case or field not found."}, 404)
        except (ReviewConflict, IntegrityError) as exc:
            self.json({"error": str(exc)}, 409)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            print(f"Workspace request failed ({type(exc).__name__}).", file=sys.stderr)
            self.json({"error": "The workspace could not complete the request."}, 500)

    def route(self, verb):
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            raise RequestError(403, "Use the local workspace address.")
        if verb == "POST":
            origin = self.headers.get("Origin")
            if (origin and origin != "http://" + host) or self.headers.get("X-Workspace-Token") != self.server.token:
                raise RequestError(403, "Reload the local workspace to submit changes.")
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        profile = query.get("profile", ["P0"])[0]
        opaque = query.get("opaque", [None])[0]
        path = parsed.path
        store = self.server.store
        if verb == "GET" and path in STATIC:
            file, mime = STATIC[path]
            self.send_payload((ASSETS / file).read_bytes(), mime + "; charset=utf-8")
        elif path == "/api/cases" and verb == "GET":
            self.json({"cases": store.list_cases(), "token": self.server.token})
        elif path == "/api/cases" and verb == "POST":
            raw = self.get_body(MAX_BYTES, "application/octet-stream")
            self.json({"case_id": store.import_bytes(raw, query.get("format", ["auto"])[0])}, 201)
        else:
            match = CASE_ROUTE.fullmatch(path)
            if not match:
                raise RequestError(404, "Page not found.")
            case_id, resource = match.groups()
            if verb == "GET" and resource == "intake":
                self.json(store.intake(case_id))
            elif verb == "GET" and resource in ("workspace", "report"):
                report = store.report(case_id, profile, opaque)
                if resource == "workspace":
                    self.json(report)
                else:
                    fmt = query.get("format", ["json"])[0]
                    if fmt not in ("txt", "json"):
                        raise ValueError("Choose txt or json.")
                    content = text_report(report) if fmt == "txt" else json.dumps(report, ensure_ascii=False, indent=2)
                    self.send_payload(content.encode(), "text/plain; charset=utf-8" if fmt == "txt" else "application/json",
                                      filename=f"investigation-{profile}.{fmt}")
            elif verb == "POST" and resource == "reviews":
                data = json.loads(self.get_body(64 * 1024, "application/json"))
                if not isinstance(data, dict):
                    raise ValueError("Supply a review object.")
                self.json({"id": store.review(case_id, profile, opaque, data)}, 201)
            else:
                raise RequestError(405, "Method not supported.")

    do_GET = functools.partialmethod(handle_request, "GET")
    do_POST = functools.partialmethod(handle_request, "POST")


def make_server(directory, port=8765, demo=True):
    store = CaseStore(directory)
    if demo:
        store.seed()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    server.token = secrets.token_urlsafe(32)
    return server
