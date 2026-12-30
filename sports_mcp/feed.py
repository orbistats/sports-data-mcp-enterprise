"""Feed sources: the Orbistats REST client and an explicit synthetic stand-in."""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SYNTHETIC_FILE = Path(__file__).with_name("synthetic_feed.json")


class FeedError(Exception):
    """A safe-to-show feed failure. Messages never contain keys or bodies."""


class FeedAuthError(FeedError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # never forward the customer key


class OrbistatsFeed:
    mode = "live"

    def __init__(self, base_url: str, api_key: str, timeout: float = 5.0) -> None:
        parsed = urllib.parse.urlparse(base_url)
        local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
            raise ValueError("base URL must use https (http is allowed for localhost only)")
        if not api_key:
            raise ValueError("an API key is required")
        self._base = base_url.rstrip("/")
        self._key = api_key
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def ping(self) -> dict:
        return self._get("/api/customer/ping", with_key=False)

    def pull(self, since: int, limit: int) -> dict:
        query = urllib.parse.urlencode({"since": since, "limit": limit})
        return self._get(f"/api/customer/provider-data?{query}", with_key=True)

    def _get(self, path: str, *, with_key: bool) -> dict:
        headers = {"Accept": "application/json"}
        if with_key:
            headers["X-Customer-Key"] = self._key
        request = urllib.request.Request(self._base + path, headers=headers)
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                raise FeedAuthError(f"feed rejected access (HTTP {exc.code})") from None
            raise FeedError(f"feed returned HTTP {exc.code}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
            raise FeedError(f"feed unreachable ({type(exc).__name__})") from None
        except ValueError:
            raise FeedError("feed response is not valid JSON") from None
        if not isinstance(payload, dict) or payload.get("ok") is False:
            raise FeedError("feed reported a failure")
        return payload


class SyntheticFeed:
    """Made-up data for demos and tests. Selected explicitly, never a fallback."""

    mode = "synthetic"

    def __init__(self, path: Path = SYNTHETIC_FILE) -> None:
        self._messages = json.loads(path.read_text(encoding="utf-8"))["messages"]

    def ping(self) -> dict:
        return {"ok": True, "service": "synthetic-feed"}

    def pull(self, since: int, limit: int) -> dict:
        page = [m for m in self._messages if m["id"] > since][:limit]
        return {"ok": True, "cursor": page[-1]["id"] if page else since, "messages": page}
