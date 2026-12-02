"""Zero-dependency stdlib HTTP server for OCR Foundry Studio."""

from __future__ import annotations

import atexit
import html
import json
import logging
import mimetypes
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, unquote, urlsplit

from .. import __version__
from .. import _rust_accel as _ra
from ..errors import InputValidationError
from .doc_synth_bridge import DocSynthBridge, DocSynthUnavailableError
from .foundry_api import FoundryService, PathConfinementError, resolve_within

_LOGGER = logging.getLogger("ocr_foundry.web.server")

_DOC_SYNTH_EXACT_GET = frozenset({"/api/catalog", "/api/dataset", "/api/self-test"})
_DOC_SYNTH_EXACT_POST = frozenset({"/api/synthesize", "/api/generate-batch"})

_EXTRA_MIME_TYPES: dict[str, str] = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def resolve_static_dir(
    explicit_dir: Path | None = None,
    *,
    repo_root: Path | None = None,
) -> Path | None:
    """Locate built SPA static assets, falling back to ``<repo>/web/dist`` if present."""
    candidates: list[Path] = []
    if explicit_dir is not None:
        candidates.append(explicit_dir)
    pkg_static = Path(__file__).resolve().parent / "static"
    candidates.append(pkg_static)
    root = repo_root or Path(__file__).resolve().parents[3]
    candidates.append(root / "web" / "dist")
    candidates.append(Path.cwd() / "web" / "dist")

    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_dir() and (resolved / "index.html").is_file():
            return resolved
    return None


def _render_fallback_html(version: str, workspace: Path) -> bytes:
    escaped_ver = html.escape(version)
    escaped_ws = html.escape(str(workspace))
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OCR Foundry Studio {escaped_ver}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2.5rem auto; max-width: 760px; padding: 0 1.25rem; color: #18181b; line-height: 1.55; }}
    code, pre {{ background: #f4f4f5; padding: 0.15rem 0.4rem; border-radius: 4px; font-size: 0.92em; }}
    .badge {{ display: inline-block; background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.85rem; font-weight: 600; }}
    ul {{ padding-left: 1.25rem; }}
  </style>
</head>
<body>
  <span class="badge">OCR Foundry API Ready</span>
  <h1>OCR Foundry Studio <code>v{escaped_ver}</code></h1>
  <p>The Python API server is running against workspace <code>{escaped_ws}</code>, but compiled frontend static assets were not found in <code>src/ocr_foundry/web/static/</code> or <code>web/dist/</code>.</p>
  <h2>Build the Web UI</h2>
  <p>Use a release wheel with bundled assets, or install Node.js and npm, then rerun <code>ocr-foundry web</code> from a source install. Check the terminal for build errors.</p>
  <h2>Active API Endpoints</h2>
  <ul>
    <li><a href="/api/health"><code>GET /api/health</code></a></li>
    <li><a href="/api/capabilities"><code>GET /api/capabilities</code></a></li>
    <li><a href="/api/foundry/info"><code>GET /api/foundry/info</code></a></li>
    <li><a href="/api/foundry/datasets"><code>GET /api/foundry/datasets</code></a></li>
    <li><a href="/api/foundry/benchmarks"><code>GET /api/foundry/benchmarks</code></a></li>
    <li><code>POST /api/foundry/preview-line</code>, <code>POST /api/foundry/verify</code>, <code>POST /api/foundry/layout/preview</code></li>
    <li><code>POST /api/foundry/jobs/{{generate,layout,combine}}</code> &amp; <code>GET /api/jobs/:id</code></li>
    <li><code>POST /api/foundry/evaluate</code> &amp; <code>POST /api/foundry/benchmarks/compare</code></li>
    <li><code>POST /api/doc-synth/export-foundry</code></li>
  </ul>
</body>
</html>
"""
    return page.encode("utf-8")


class FoundryWebServer(ThreadingHTTPServer):
    """Threaded stdlib HTTP server holding Foundry and Doc-Synth runtime state."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        workspace: Path,
        doc_synth_dir: Path | None = None,
        static_dir: Path | None = None,
        repo_root: Path | None = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]
        )
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.static_dir = resolve_static_dir(static_dir, repo_root=self.repo_root)
        self.foundry_service = FoundryService(self.workspace, repo_root=self.repo_root)
        self.doc_synth_bridge = DocSynthBridge(
            self.workspace,
            doc_synth_dir=doc_synth_dir,
            repo_root=self.repo_root,
        )
        super().__init__(server_address, FoundryRequestHandler)

    def server_close(self) -> None:
        try:
            self.doc_synth_bridge.shutdown()
        finally:
            super().server_close()


class FoundryRequestHandler(BaseHTTPRequestHandler):
    """HTTP request router for OCR Foundry APIs, Doc-Synth bridge, and static SPA."""

    protocol_version = "HTTP/1.1"

    @property
    def _foundry_server(self) -> FoundryWebServer:
        return cast("FoundryWebServer", self.server)

    def log_message(self, format: str, *args: Any) -> None:
        _LOGGER.debug("%s - %s", self.address_string(), format % args)

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        *,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._send_bytes(status, body, content_type="application/json; charset=utf-8")

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return {}
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length < 0:
            raise ValueError("Negative Content-Length header")
        if length > 32 * 1024 * 1024:
            raise ValueError("Request payload exceeds 32 MiB limit")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        if not raw.strip():
            return {}
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def _read_raw_body(self) -> bytes:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return b""
        length = int(raw_len)
        if length <= 0:
            return b""
        if length > 32 * 1024 * 1024:
            raise ValueError("Request payload exceeds 32 MiB limit")
        return self.rfile.read(length)

    def _capabilities_payload(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "workspace": str(self._foundry_server.workspace),
            "static_built": self._foundry_server.static_dir is not None,
            "foundry": {
                "available": True,
                "rust_accel": bool(_ra.HAS_RUST_ACCEL),
                "commands": [
                    "generate",
                    "combine",
                    "layout",
                    "verify",
                    "view",
                    "evaluate",
                    "benchmark",
                    "web",
                ],
            },
            "doc_synth": self._foundry_server.doc_synth_bridge.probe_capabilities(),
        }

    def _handle_doc_synth_proxy(self, path_and_query: str, method: str) -> None:
        raw_path = urlsplit(path_and_query).path
        decoded = unquote(raw_path)
        if "\x00" in decoded or "\\" in decoded:
            raise PathConfinementError("Forbidden path in doc-synth route")
        rel_parts = [part for part in decoded.split("/") if part not in ("", ".")]
        if ".." in rel_parts:
            raise PathConfinementError(f"Path traversal is forbidden: {raw_path!r}")

        body = self._read_raw_body() if method == "POST" else None
        content_type = self.headers.get("Content-Type")
        status, headers, resp_bytes = self._foundry_server.doc_synth_bridge.forward(
            method,
            path_and_query,
            body=body,
            content_type=content_type,
        )
        ctype = (
            headers.get("Content-Type") or headers.get("content-type") or "application/octet-stream"
        )
        self._send_bytes(status, resp_bytes, content_type=ctype)

    @staticmethod
    def _is_doc_synth_get(path: str) -> bool:
        return (
            path in _DOC_SYNTH_EXACT_GET
            or path.startswith("/api/dataset/page/")
            or path.startswith("/sample_output/")
            or path == "/sample_output"
        )

    def _serve_static(self, raw_path: str) -> None:
        decoded = unquote(raw_path)
        if "\x00" in decoded:
            self._send_json(
                HTTPStatus.FORBIDDEN, {"error": "Forbidden path", "code": "PATH_FORBIDDEN"}
            )
            return

        rel_parts = [part for part in decoded.split("/") if part not in ("", ".")]
        if ".." in rel_parts:
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"error": "Path traversal is forbidden", "code": "PATH_FORBIDDEN"},
            )
            return

        static_dir = self._foundry_server.static_dir
        if static_dir is None:
            html_bytes = _render_fallback_html(__version__, self._foundry_server.workspace)
            self._send_bytes(HTTPStatus.OK, html_bytes, content_type="text/html; charset=utf-8")
            return

        rel_str = "/".join(rel_parts)
        try:
            target = resolve_within(static_dir, rel_str, allow_root=True)
        except PathConfinementError as exc:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc), "code": "PATH_FORBIDDEN"})
            return

        if target.is_dir():
            target = target / "index.html"

        if not target.is_file():
            # SPA fallback to index.html for client-side routes.
            target = static_dir / "index.html"
            if not target.is_file():
                html_bytes = _render_fallback_html(__version__, self._foundry_server.workspace)
                self._send_bytes(HTTPStatus.OK, html_bytes, content_type="text/html; charset=utf-8")
                return

        suffix = target.suffix.lower()
        content_type = (
            _EXTRA_MIME_TYPES.get(suffix)
            or mimetypes.guess_type(str(target))[0]
            or "application/octet-stream"
        )
        self._send_bytes(HTTPStatus.OK, target.read_bytes(), content_type=content_type)

    def _dispatch(self, method: str) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path or "/"
        query = parse_qs(parsed.query, keep_blank_values=False)
        path_and_query = f"{path}?{parsed.query}" if parsed.query else path

        try:
            if method == "GET":
                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, {"ok": True, "version": __version__})
                    return
                if path == "/api/capabilities":
                    self._send_json(HTTPStatus.OK, self._capabilities_payload())
                    return
                if path == "/api/foundry/info":
                    fonts_dir = query.get("fonts_dir", [None])[0]
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.get_info(fonts_dir)
                    )
                    return
                if path == "/api/foundry/datasets":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.list_datasets()
                    )
                    return
                if path == "/api/foundry/lmdb":
                    lmdb_path = query.get("path", [""])[0]
                    offset = int(query.get("offset", ["0"])[0])
                    limit = int(query.get("limit", ["24"])[0])
                    self._send_json(
                        HTTPStatus.OK,
                        self._foundry_server.foundry_service.read_lmdb(
                            lmdb_path, offset=offset, limit=limit
                        ),
                    )
                    return
                if path == "/api/foundry/benchmarks":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.list_benchmarks()
                    )
                    return
                if path == "/api/jobs":
                    self._send_json(
                        HTTPStatus.OK,
                        {"jobs": self._foundry_server.foundry_service.jobs.list_jobs()},
                    )
                    return
                if path.startswith("/api/jobs/"):
                    job_id = path[len("/api/jobs/") :].strip("/")
                    job = self._foundry_server.foundry_service.jobs.get(job_id)
                    if job is None:
                        self._send_json(
                            HTTPStatus.NOT_FOUND,
                            {"error": f"Job not found: {job_id}", "code": "NOT_FOUND"},
                        )
                        return
                    self._send_json(HTTPStatus.OK, job)
                    return
                if self._is_doc_synth_get(path):
                    self._handle_doc_synth_proxy(path_and_query, "GET")
                    return
                if path.startswith("/api/"):
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": f"Unknown API endpoint: {path}", "code": "NOT_FOUND"},
                    )
                    return
                self._serve_static(path)
                return

            if method == "POST":
                if path in _DOC_SYNTH_EXACT_POST:
                    self._handle_doc_synth_proxy(path_and_query, "POST")
                    return

                payload = self._read_json_body()
                if path == "/api/foundry/preview-line":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.preview_line(payload)
                    )
                    return
                if path == "/api/foundry/verify":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.verify_methods(payload)
                    )
                    return
                if path == "/api/foundry/layout/preview":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.layout_preview(payload)
                    )
                    return
                if path == "/api/foundry/jobs/generate":
                    job = self._foundry_server.foundry_service.start_generate_job(payload)
                    self._send_json(HTTPStatus.ACCEPTED, {"job_id": job["id"], "job": job})
                    return
                if path == "/api/foundry/jobs/layout":
                    job = self._foundry_server.foundry_service.start_layout_job(payload)
                    self._send_json(HTTPStatus.ACCEPTED, {"job_id": job["id"], "job": job})
                    return
                if path == "/api/foundry/jobs/combine":
                    job = self._foundry_server.foundry_service.start_combine_job(payload)
                    self._send_json(HTTPStatus.ACCEPTED, {"job_id": job["id"], "job": job})
                    return
                if path == "/api/foundry/evaluate":
                    self._send_json(
                        HTTPStatus.OK, self._foundry_server.foundry_service.evaluate(payload)
                    )
                    return
                if path == "/api/foundry/benchmarks/compare":
                    self._send_json(
                        HTTPStatus.OK,
                        self._foundry_server.foundry_service.compare_benchmark(payload),
                    )
                    return
                if path == "/api/doc-synth/export-foundry":
                    self._send_json(
                        HTTPStatus.OK,
                        self._foundry_server.foundry_service.export_doc_synth_to_foundry(payload),
                    )
                    return

                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": f"Unknown API endpoint: {path}", "code": "NOT_FOUND"},
                )
                return

            self._send_json(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": f"Method {method} not allowed", "code": "METHOD_NOT_ALLOWED"},
            )

        except DocSynthUnavailableError as exc:
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {
                    "error": str(exc),
                    "code": "DOC_SYNTH_UNAVAILABLE",
                    "capabilities": exc.capabilities,
                },
            )
        except PathConfinementError as exc:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc), "code": "PATH_FORBIDDEN"})
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc), "code": "NOT_FOUND"})
        except FileExistsError as exc:
            self._send_json(HTTPStatus.CONFLICT, {"error": str(exc), "code": "ALREADY_EXISTS"})
        except (ValueError, InputValidationError, KeyError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "code": "BAD_REQUEST"})
        except Exception as exc:
            _LOGGER.exception("Unhandled error handling %s %s", method, self.path)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": str(exc), "code": "INTERNAL_ERROR"},
            )

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Allow", "GET, HEAD, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def create_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    workspace: str | Path = "./output",
    doc_synth_dir: str | Path | None = None,
    static_dir: str | Path | None = None,
    repo_root: str | Path | None = None,
) -> FoundryWebServer:
    """Create a configured ``FoundryWebServer`` bound to ``(host, port)``."""
    return FoundryWebServer(
        (host, int(port)),
        workspace=Path(workspace),
        doc_synth_dir=Path(doc_synth_dir) if doc_synth_dir else None,
        static_dir=Path(static_dir) if static_dir else None,
        repo_root=Path(repo_root) if repo_root else None,
    )


def serve(
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    workspace: str | Path = "./output",
    doc_synth_dir: str | Path | None = None,
    open_browser: bool = False,
    static_dir: Path | None = None,
) -> int:
    """Start the OCR Foundry Studio HTTP server and block until interrupted."""
    server = create_server(
        host=host,
        port=port,
        workspace=workspace,
        doc_synth_dir=doc_synth_dir,
        static_dir=static_dir,
    )
    atexit.register(server.doc_synth_bridge.shutdown)

    bound_host, bound_port = server.server_address[:2]
    display_host = "127.0.0.1" if bound_host in ("0.0.0.0", "::", "") else bound_host
    url = f"http://{display_host}:{bound_port}/"

    print(f"OCR Foundry Studio v{__version__}")
    print(f"  Listening : {url}")
    print(f"  Workspace : {server.workspace}")
    if server.static_dir is not None:
        print(f"  Static UI : {server.static_dir}")
    else:
        print(
            "  Static UI : built-in status page (install a release wheel or check source build output)"
        )

    if open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down OCR Foundry Studio...")
    finally:
        server.server_close()
    return 0
