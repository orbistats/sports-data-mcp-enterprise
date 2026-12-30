"""Call the server over stdio with synthetic data: python examples/demo_client.py"""
import json
import sys

import anyio
from mcp import Client, StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "sports_mcp.server", "--synthetic"])
    async with Client(params) as client:
        for name, args in [("refresh_feed", {}), ("list_events", {"live_only": True}),
                           ("get_event", {"event_id": "SYN-1"})]:
            result = await client.call_tool(name, args)
            print(f"== {name}\n{json.dumps(result.structured_content, indent=2)}")


anyio.run(main)
