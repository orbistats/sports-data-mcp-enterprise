import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from sports_mcp.feed import FeedAuthError, FeedError, OrbistatsFeed, SyntheticFeed
from sports_mcp.guard import RateLimiter, clean
from sports_mcp.service import FeedService


def service(**kwargs):
    s = FeedService(SyntheticFeed(), **kwargs)
    s.refresh()
    return s


def test_refresh_is_incremental():
    s = service()
    assert s.cursor == 3 and s.refresh()["updates_stored"] == 0


def test_paging_collects_everything():
    s = FeedService(SyntheticFeed(), page_size=1)
    result = s.refresh()
    assert result["updates_stored"] == 3 and s.cursor == 3


def test_livescore_and_odds_join_on_id():
    s = service()
    assert {r["dataType"] for r in s.get_event("SYN-1")["records"]} == {"Livescore", "InPlay"}
    markets = s.get_markets("SYN-1")["records"][0]["markets"]
    assert markets[0]["bets"][0]["price"] == "1.50"


def test_empty_string_score_becomes_null():
    assert service().get_event("SYN-2")["records"][0]["score"] is None


def test_sport_allowlist_applies_before_caching():
    s = service(allowed_sports=["cricket"])
    assert [e["orbistatsId"] for e in s.list_events()["events"]] == ["SYN-2"]
    assert s.get_event("SYN-1")["found"] is False


def test_cache_is_bounded():
    assert service(max_events=1).list_events()["total"] == 1


def test_clean_strips_controls_and_truncates():
    assert clean("a\x00b\u202e" + "x" * 500) == "ab" + "x" * 198
    assert len(clean(list(range(99)))) == 50


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert [limiter.allow(), limiter.allow(), limiter.allow()] == [True, True, False]
    now[0] = 60
    assert limiter.allow()


def test_https_is_required():
    with pytest.raises(ValueError):
        OrbistatsFeed("http://example.com", "k")


@pytest.fixture
def stub():
    state = {"status": 200, "body": b"", "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state["seen"].append((self.path, self.headers.get("X-Customer-Key")))
            self.send_response(state["status"])
            if state["status"] == 302:
                self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", str(len(state["body"])))
            self.end_headers()
            self.wfile.write(state["body"])

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()
    server.server_close()


def test_key_is_sent_for_data_but_not_ping(stub):
    stub["body"] = json.dumps({"ok": True, "cursor": 0, "messages": []}).encode()
    feed = OrbistatsFeed(stub["url"], "test-key")
    feed.ping()
    feed.pull(5, 10)
    assert stub["seen"] == [("/api/customer/ping", None),
                            ("/api/customer/provider-data?since=5&limit=10", "test-key")]


def test_rejected_key_is_not_retried(stub):
    stub["status"] = 401
    s = FeedService(OrbistatsFeed(stub["url"], "bad"))
    for _ in range(2):
        with pytest.raises(FeedAuthError):
            s.refresh()
    assert len(stub["seen"]) == 1


@pytest.mark.parametrize("status,body", [
    (500, b""), (302, b""), (200, b"nope"), (200, b'{"ok": false}'), (200, b'{"ok": true}'),
])
def test_bad_replies_raise_safe_errors(stub, status, body):
    stub["status"], stub["body"] = status, body
    with pytest.raises(FeedError) as err:
        FeedService(OrbistatsFeed(stub["url"], "secret-key")).refresh()
    assert "secret-key" not in str(err.value)
