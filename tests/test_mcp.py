"""Exercises the server with the official MCP Python SDK client."""
import sys

import anyio
from mcp import Client, StdioServerParameters

from sports_mcp.feed import SyntheticFeed
from sports_mcp.guard import RateLimiter
from sports_mcp.server import build_server
from sports_mcp.service import FeedService

TOOLS = {"check_feed_health", "refresh_feed", "list_events", "get_event", "get_markets"}


def session(target, body):
    async def main():
        async with Client(target) as client:
            return await body(client)

    return anyio.run(main)


def server(per_minute=60):
    return build_server(FeedService(SyntheticFeed()), RateLimiter(per_minute))


def test_all_tools_are_listed_as_read_only():
    async def body(client):
        return (await client.list_tools()).tools

    tools = session(server(), body)
    assert {t.name for t in tools} == TOOLS
    assert all(t.annotations.read_only_hint for t in tools)


def test_refresh_then_query():
    async def body(client):
        await client.call_tool("refresh_feed", {})
        return await client.call_tool("list_events", {"live_only": True})

    result = session(server(), body)
    assert not result.is_error
    assert result.structured_content["data_mode"] == "synthetic"
    assert result.structured_content["total"] == 2


def test_invalid_arguments_are_rejected():
    async def body(client):
        return [await client.call_tool("get_event", {"event_id": "../etc"}),
                await client.call_tool("list_events", {"limit": 1000})]

    assert all(r.is_error for r in session(server(), body))


def test_rate_limit_is_reported():
    async def body(client):
        await client.call_tool("refresh_feed", {})
        return await client.call_tool("list_events", {})

    result = session(server(per_minute=1), body)
    assert result.is_error and "rate limit" in result.content[0].text


def test_real_stdio_process():
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "sports_mcp.server", "--synthetic"])

    async def body(client):
        await client.call_tool("refresh_feed", {})
        return await client.call_tool("get_markets", {"event_id": "SYN-1"})

    assert session(params, body).structured_content["found"] is True
