"""
Vercel-funksjon: lager dashboard-bildet i det øyeblikket Kindle-en ber om det.

  GET  /api/dash?token=...   -> PNG
  HEAD /api/dash?token=...   -> bare headere (Kindle-en stiller klokka fra Date)

Innstillinger (Environment Variables i Vercel): DASH_TOKEN (påkrevd), CAL_ICS_URLS,
og valgfritt DASH_SIZE, NEWS_FEEDS, NEWS_MIN, NEWS_COUNT, DASH_LAT, DASH_LON, DASH_PLACE.
"""
import hmac
import io
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
import generate  # noqa: E402


def _authorized(path: str) -> bool:
    token = os.environ.get("DASH_TOKEN", "")
    given = parse_qs(urlparse(path).query).get("token", [""])[0]
    return bool(token) and hmac.compare_digest(given, token)


class handler(BaseHTTPRequestHandler):
    def _deny(self):
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def do_HEAD(self):
        if not _authorized(self.path):
            return self._deny()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self):
        if not _authorized(self.path):
            self._deny()
            self.wfile.write(b"Not found")
            return
        img, summary = generate.build_image()
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        data = buf.getvalue()
        print(f"Dashboard laget ({summary})")
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
