# Orbistats contract notes

Reviewed on 30 December 2026 against public pages. Nothing was tested against a live customer account.

| Item | Status | Source |
|---|---|---|
| `GET /api/customer/ping`, no key | Documented | https://docs.orbistats.com/getting-started/first-api-request.html |
| `GET /api/customer/provider-data` with `since`, `limit` | Documented | same |
| `X-Customer-Key` header | Documented | same |
| Message fields under `data` | Documented | https://docs.orbistats.com/api-reference/events.html |
| `markets[].providerMarket`, `open`, `bets[].name/line/price` | Documented | https://docs.orbistats.com/getting-started/quickstart.html |
| Error codes and bodies | Not published on reviewed pages | - |
| Backlog size and replay window | Not verified | - |
