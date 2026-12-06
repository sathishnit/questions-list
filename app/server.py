#!/usr/bin/env python3
"""Local web server to browse and print chapter-wise Markdown question files."""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHAPTERS_DIR = PROJECT_ROOT / "chapters"
DIAGRAMS_DIR = PROJECT_ROOT / "diagrams"
STATIC_DIR = Path(__file__).resolve().parent / "static"


def list_chapters() -> list[dict]:
    """Return ordered metadata for all chapter Markdown files."""
    chapters: list[dict] = []
    for path in sorted(CHAPTERS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), path.stem)
        title = re.sub(r"^#\s*", "", first_line)
        q_count = sum(1 for ln in text.splitlines() if re.match(r"^\d+\.\s+", ln.strip()))
        chapters.append(
            {
                "slug": path.stem,
                "filename": path.name,
                "title": title,
                "question_count": q_count,
            }
        )
    return chapters


class ChapterRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving the viewer UI, chapter Markdown API, and SVG diagrams."""

    def log_message(self, format: str, *args: object) -> None:
        # Keep daemon logs concise
        super().log_message(format, *args)

    def _send_bytes(self, body: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(data, "application/json; charset=utf-8", status=status)

    def _serve_file(self, base_dir: Path, rel_path: str) -> None:
        target = (base_dir / unquote(rel_path)).resolve()
        if not target.is_relative_to(base_dir.resolve()) or not target.is_file():
            self._send_json({"error": "File not found"}, status=HTTPStatus.NOT_FOUND)
            return
        mime_type, _ = mimetypes.guess_type(target.name)
        if target.suffix.lower() == ".svg":
            mime_type = "image/svg+xml"
        elif not mime_type:
            mime_type = "application/octet-stream"
        if mime_type.startswith("text/") or mime_type in ("application/javascript", "image/svg+xml"):
            mime_type = f"{mime_type}; charset=utf-8"
        self._send_bytes(target.read_bytes(), mime_type)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self._serve_file(STATIC_DIR, "index.html")
            return

        if path == "/api/chapters":
            self._send_json({"chapters": list_chapters()})
            return

        if path.startswith("/api/chapters/"):
            slug = unquote(path.removeprefix("/api/chapters/")).removesuffix(".md")
            target = (CHAPTERS_DIR / f"{slug}.md").resolve()
            if not target.is_relative_to(CHAPTERS_DIR.resolve()) or not target.is_file():
                self._send_json({"error": "Chapter not found"}, status=HTTPStatus.NOT_FOUND)
                return
            md_text = target.read_text(encoding="utf-8")
            first_line = next((ln.strip() for ln in md_text.splitlines() if ln.strip()), slug)
            title = re.sub(r"^#\s*", "", first_line)
            self._send_json({"slug": slug, "filename": target.name, "title": title, "markdown": md_text})
            return

        if path.startswith("/diagrams/"):
            rel = path.removeprefix("/diagrams/")
            self._serve_file(DIAGRAMS_DIR, rel)
            return

        if path.startswith("/static/"):
            rel = path.removeprefix("/static/")
            self._serve_file(STATIC_DIR, rel)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def _get_lan_ip() -> str | None:
    """Best-effort detection of the active LAN/Wi-Fi IPv4 address without sending packets."""
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve chapter-wise Markdown question files locally.")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface to bind (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    args = parser.parse_args()

    server = ReusableThreadingHTTPServer((args.host, args.port), ChapterRequestHandler)
    if args.host == "0.0.0.0":
        print(f"Serving Questions List viewer at http://127.0.0.1:{args.port}", flush=True)
        lan_ip = _get_lan_ip()
        if lan_ip and lan_ip != "127.0.0.1":
            print(f"Network (Wi-Fi/LAN) URL: http://{lan_ip}:{args.port}", flush=True)
    else:
        print(f"Serving Questions List viewer at http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
