"""Serve the built web app (``frontend/dist``) from the API process (ARCHITECTURE section 7).

The frontend is reached only when no API route matched, so it can never shadow one, and every
path under ``/api`` keeps the JSON answers of the API.
"""

import base64
import hashlib
import mimetypes
import re
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send

FRONTEND_DIST = Path(__file__).resolve().parents[4] / "frontend" / "dist"

_INDEX = "index.html"
_ASSETS_PREFIX = "/assets/"
# Vite puts a content hash in the name of everything under assets/, so a name never changes content.
_ASSET_CACHE = "public, max-age=31536000, immutable"
_PAGE_CACHE = "no-cache"
_INLINE_SCRIPT = re.compile(r"<script>(.*?)</script>", re.DOTALL)

# Python takes these from the Windows registry, where they can be wrong, and a browser refuses a
# module script with the wrong type.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("font/woff2", ".woff2")


def _content_security_policy(index_html: str) -> str:
    """NFR-SEC-07: everything comes from this origin. The theme script of index.html is allowed by
    its hash. Inline styles are allowed because the dialog library injects a style element."""
    hashes = [
        f"'sha256-{base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()}'"
        for body in _INLINE_SCRIPT.findall(index_html)
    ]
    return "; ".join(
        (
            "default-src 'self'",
            " ".join(("script-src 'self'", *hashes)),
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data:",
            "font-src 'self'",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        )
    )


def serve_frontend(app: FastAPI, dist: Path) -> None:
    """Add the built app at ``/`` when ``dist`` holds one; otherwise leave the API as it is.

    A path that is not a file gets index.html so the client router can handle it, except under
    ``/assets/`` where a missing file must stay a 404.
    """
    index = dist / _INDEX
    if not index.is_file():
        return
    files = StaticFiles(directory=dist)
    # read_text normalizes line endings as an HTML parser does before the script is hashed.
    policy = _content_security_policy(index.read_text(encoding="utf-8"))
    unmatched_api = app.router.default

    async def _file_or_index(scope: Scope) -> Response:
        try:
            return await files.get_response(files.get_path(scope), scope)
        except HTTPException as error:
            if error.status_code != 404 or scope["path"].startswith(_ASSETS_PREFIX):
                raise
        return await files.get_response(_INDEX, scope)

    async def _frontend(scope: Scope, receive: Receive, send: Send) -> None:
        path: str = scope["path"]
        is_api = path == "/api" or path.startswith("/api/")
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD") or is_api:
            await unmatched_api(scope, receive, send)
            return
        response = await _file_or_index(scope)
        cached = path.startswith(_ASSETS_PREFIX)
        response.headers["Cache-Control"] = _ASSET_CACHE if cached else _PAGE_CACHE
        response.headers["Content-Security-Policy"] = policy
        response.headers["X-Content-Type-Options"] = "nosniff"
        # The phone page carries its token in the address.
        response.headers["Referrer-Policy"] = "no-referrer"
        await response(scope, receive, send)

    app.router.default = _frontend
