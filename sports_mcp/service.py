"""Local cache built from feed pulls. The feed has no REST lookup by event id."""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Iterable

from .feed import FeedAuthError, FeedError
from .guard import clean

SUMMARY_FIELDS = ("orbistatsId", "dataType", "name", "sport", "league", "status", "live",
                  "startDate", "lastUpdate")


class FeedService:
    def __init__(self, feed, *, allowed_sports: Iterable[str] | None = None,
                 max_events: int = 5000, page_size: int = 500, max_pages: int = 5) -> None:
        self.feed = feed
        self.allowed = (None if allowed_sports is None
                        else {s.strip().casefold() for s in allowed_sports if s.strip()})
        self.max_events, self.page_size, self.max_pages = max_events, page_size, max_pages
        self.cursor = 0
        self._events: OrderedDict[tuple[str, str], dict] = OrderedDict()
        self._lock = threading.Lock()
        self._auth_failed = False

    def health(self) -> dict:
        reply = self.feed.ping()
        return self._wrap(healthy=reply.get("ok") is True,
                          cached_events=len(self._events), cursor=self.cursor)

    def refresh(self) -> dict:
        with self._lock:
            if self._auth_failed:
                raise FeedAuthError("access was rejected earlier; fix the key and restart")
            stored = skipped = 0
            has_more = False
            for _ in range(self.max_pages):
                try:
                    reply = self.feed.pull(self.cursor, self.page_size)
                except FeedAuthError:
                    self._auth_failed = True
                    raise
                cursor, messages = reply.get("cursor"), reply.get("messages")
                if type(cursor) is not int or not isinstance(messages, list):
                    raise FeedError("feed response is missing cursor or messages")
                for message in messages:
                    if self._store(message):
                        stored += 1
                    else:
                        skipped += 1
                advanced = cursor != self.cursor
                self.cursor = cursor  # safe: the page is already in the cache
                has_more = len(messages) >= self.page_size and advanced
                if not has_more:
                    break
            return self._wrap(updates_stored=stored, updates_skipped=skipped,
                              cached_events=len(self._events), cursor=self.cursor,
                              has_more=has_more)

    def _store(self, message) -> bool:
        data = message.get("data") if isinstance(message, dict) else None
        if not isinstance(data, dict):
            return False
        event_id, kind = data.get("orbistatsId"), data.get("dataType")
        if not isinstance(event_id, str) or not isinstance(kind, str) or not event_id:
            return False
        if self.allowed is not None and str(data.get("sport", "")).casefold() not in self.allowed:
            return False
        key = (event_id, kind)
        self._events[key] = data
        self._events.move_to_end(key)
        while len(self._events) > self.max_events:
            self._events.popitem(last=False)
        return True

    def list_events(self, sport: str = "", data_type: str = "", live_only: bool = False,
                    limit: int = 20) -> dict:
        with self._lock:
            matches = [
                d for d in reversed(self._events.values())
                if (not sport or str(d.get("sport", "")).casefold() == sport.casefold())
                and (not data_type or d.get("dataType") == data_type)
                and (not live_only or d.get("live") is True)
            ]
        page = [clean({k: d.get(k) for k in SUMMARY_FIELDS}) for d in matches[:limit]]
        return self._wrap(total=len(matches), returned=len(page), events=page)

    def _records(self, event_id: str) -> list[dict]:
        with self._lock:
            return [d for (i, _), d in self._events.items() if i == event_id]

    def get_event(self, event_id: str) -> dict:
        records = []
        for d in self._records(event_id):
            item = {k: d.get(k) for k in SUMMARY_FIELDS}
            item["participants"] = d.get("participants")
            score = d.get("score")
            item["score"] = score if isinstance(score, dict) else None  # "" on odds rows
            records.append(clean(item))
        return self._wrap(found=bool(records), records=records)

    def get_markets(self, event_id: str) -> dict:
        records = []
        for d in self._records(event_id):
            markets = d.get("markets")
            if isinstance(markets, list) and markets:
                records.append({"dataType": clean(d.get("dataType")),
                                "lastUpdate": clean(d.get("lastUpdate")),
                                "total_markets": len(markets),
                                "truncated": len(markets) > 50,
                                "markets": clean(markets)})
        return self._wrap(found=bool(records), records=records)

    def _wrap(self, **body) -> dict:
        return {"data_mode": self.feed.mode, **body}
