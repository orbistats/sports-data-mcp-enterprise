[![Orbistats - Sports Data MCP Enterprise Server](assets/banner.png)](https://orbistats.com)

# Sports Data MCP Enterprise

A read-only Model Context Protocol (MCP) server that lets an AI assistant query a sports data feed through a small set of guarded tools. Written in Python, with a synthetic mode that runs without an API key.

> All demo matches and prices are **synthetic**. This is an educational reference server. It is not an official Orbistats SDK or product, and it has not been certified for production use.

## Table of contents

- [What is a sports data MCP server?](#what-is-a-sports-data-mcp-server)
- [What "enterprise" means here](#what-enterprise-means-here)
- [Architecture](#architecture)
- [Tools](#tools)
- [About Orbistats](#about-orbistats)
- [Getting started](#getting-started)
- [Connecting an MCP client](#connecting-an-mcp-client)
- [Using live Orbistats data](#using-live-orbistats-data)
- [Configuration](#configuration)
- [Error handling](#error-handling)
- [Security model](#security-model)
- [Testing](#testing)
- [Limitations](#limitations)
- [FAQ](#faq)
- [Contributing, security and license](#contributing-security-and-license)

## What is a sports data MCP server?

The [Model Context Protocol](https://modelcontextprotocol.io) is an open protocol for connecting AI applications to external tools and data. An MCP server describes its tools, and a client lets the model call them with structured arguments.

A sports data MCP server sits between an assistant and a feed. Instead of guessing a score from training data, the assistant calls a tool and answers from what the feed returned. Typical questions are:

- Which matches are live in the cached feed?
- What is the current score for this event?
- Which markets are open, and at what decimal price?

The server, not the model, holds the API key and decides what can be asked.

## What "enterprise" means here

| Concern | What this server does |
|---|---|
| Write access | Offers no tool that changes anything upstream |
| Credentials | Reads the key from the environment; never returns it |
| Entitlements | Optional sport allowlist, applied before data is cached |
| Abuse and loops | Per-process limit on tool calls per minute |
| Large payloads | Caps on rows, markets, text length and cache size |
| Untrusted text | Strips control characters; tells the client that feed text is data |
| Auditability | One JSON line per tool call on stderr |
| Honesty | Every successful result states `data_mode` |

It does **not** include multi-user authentication, tenant isolation or a hosted HTTP transport. See [Limitations](#limitations).

## Architecture

```mermaid
flowchart LR
    C[MCP client] <-- stdio --> S[MCP server]
    S --> G[Rate limit, validation, audit]
    G --> K[(Local event cache)]
    K --> F[Feed client]
    F -- GET with X-Customer-Key --> O[Orbistats customer feed]
```

The documented customer feed is a stream of messages with a cursor, not a lookup by event ID. So `refresh_feed` pulls new messages into an in-memory cache, and the other tools read that cache. Records are joined on `orbistatsId`, one per data type (`PreMatch`, `InPlay`, `Livescore`).

More detail: [docs/architecture.md](docs/architecture.md).

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `check_feed_health` | none | Ping result, cache size, cursor |
| `refresh_feed` | none | Updates stored and skipped, `has_more` |
| `list_events` | `sport`, `data_type`, `live_only`, `limit` (1 to 50) | Cached records, newest update first |
| `get_event` | `event_id` | Status, participants and score |
| `get_markets` | `event_id` | Cached odds markets |

All five are annotated as read-only. Annotations are hints to the client, so the real protection is that no write code exists.

## About Orbistats

[Orbistats](https://orbistats.com) provides sports data and odds APIs. The website lists 13 sports: football, basketball, American football, cricket, tennis, baseball, esports, combat sports, volleyball, handball, ice hockey, golf and horse racing.

| Product | Useful for an assistant that needs |
|---|---|
| [Sports Data API](https://orbistats.com/api/sports-data-api.html) | Fixtures, results, scores and odds |
| [Live Scores API](https://orbistats.com/api/live-scores-api.html) | Match state while play is on |
| [Sports Statistics API](https://orbistats.com/api/sports-statistics-api.html) | Team and player numbers |
| [Odds API](https://orbistats.com/api/odds-api.html) | Pre-match and live prices |
| [Historical Sports Data API](https://orbistats.com/api/historical-sports-data-api.html) | Past results for analysis |
| [WebSocket API](https://orbistats.com/api/websocket-api.html) | Streaming instead of polling |
| [Webhooks API](https://orbistats.com/api/webhooks-api.html) | Push delivery to your backend |

This server uses only the customer feed pull and ping routes. Coverage depends on sport, competition and account. See [plans and pricing](https://orbistats.com/pricing.html), [request access](https://orbistats.com/request-access.html) and the [Orbistats developer documentation](https://docs.orbistats.com/).

## Getting started

### Prerequisites

- Python 3.10 or newer
- An MCP client, only if you want to chat with the data
- For live data, an Orbistats customer key and host

### Install and try it without a key

```bash
git clone https://github.com/orbistats/sports-data-mcp-enterprise.git
cd sports-data-mcp-enterprise
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[test]"
python examples/demo_client.py
```

The demo starts the server as a subprocess, refreshes the synthetic feed and calls two query tools.

## Connecting an MCP client

Many desktop clients accept a configuration like [examples/mcp-config.json](examples/mcp-config.json):

```json
{
  "mcpServers": {
    "orbistats-sports-data": {
      "command": "/absolute/path/to/.venv/bin/sports-data-mcp",
      "args": ["--synthetic"]
    }
  }
}
```

File location and format differ between clients, so check your client's documentation. This server has been tested with the official MCP Python SDK client only, not with any specific desktop application.

Example prompt: "Refresh the sports feed, list the live matches and tell me whether the data is synthetic."

## Using live Orbistats data

The feed client follows the public [quickstart](https://docs.orbistats.com/getting-started/quickstart.html) and [event reference](https://docs.orbistats.com/api-reference/events.html).

```bash
export ORBISTATS_BASE_URL="YOUR_BASE_URL"   # supplied by Orbistats
export ORBISTATS_KEY="YOUR_CUSTOMER_KEY"
sports-data-mcp
```

Without `--synthetic` the server needs both values and stops if they are missing. It never falls back to demo data. Clients that launch the server usually need these set in their own `env` block; keep that file private.

Route-by-route notes are in [docs/orbistats-contract.md](docs/orbistats-contract.md). Live behaviour has not been tested with a customer account.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ORBISTATS_BASE_URL` | none | REST host |
| `ORBISTATS_KEY` | none | Customer key |
| `SPORTS_MCP_ALLOWED_SPORTS` | all | Comma separated, matched to the feed's `sport` label |
| `SPORTS_MCP_CALLS_PER_MINUTE` | 60 | Tool call limit |

## Error handling

| Condition | Behaviour |
|---|---|
| HTTP 401 or 403 | Reported; no further data pulls until restart |
| Other HTTP error, timeout or bad JSON | Short error without key or response body; try `refresh_feed` again |
| Redirect | Not followed, so the key is never forwarded |
| Invalid arguments | Rejected by schema before any feed call |
| Too many calls | `rate limit reached` |
| Unreadable or non-allowed message | Skipped and counted |

## Security model

- Keep the server on a trusted machine. Anyone who controls the client can use the key's access.
- Feed strings can contain text written to steer a model. Cleaning limits size and hidden characters but **cannot** make text safe, so do not give the same assistant powerful write tools without human approval.
- Data returned by tools goes to your AI provider. Confirm that your data licence allows this.
- Do not commit keys or real feed payloads.

## Testing

```bash
pytest -q
```

Tests cover paging, the sport allowlist, cache limits, text cleaning, rate limiting, key handling against a local HTTP stub, argument validation and a real stdio session. CI runs on Python 3.10 to 3.13.

## Limitations

- stdio transport only; no hosted HTTP, OAuth or per-user permissions
- Cache and cursor live in memory, so a restart pulls again from the start
- A large backlog may need several `refresh_feed` calls
- No freshness guarantee: the answer is as recent as the last refresh
- Dates are passed through as received and carry no time zone
- No statistics, history, settlement or streaming tools

## FAQ

**Can the assistant place bets?**
No. There is no tool for placing bets or changing data.

**Why is one match listed twice?**
Each data type is a separate record. Livescore carries the score and InPlay carries markets.

**Can I use another sports provider?**
Yes. Implement `ping()`, `pull(since, limit)` and `mode`, then map its messages to the fields `FeedService` reads.

## Contributing, security and license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Code and synthetic data are under the [MIT License](LICENSE). Orbistats names and logos are not covered by it.

---

Built around the [Orbistats sports data platform](https://orbistats.com).
