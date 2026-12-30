# Architecture

```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant Feed
    Client->>Server: refresh_feed
    Server->>Feed: provider-data?since=cursor
    Feed-->>Server: messages, cursor
    Server->>Server: filter and cache
    Client->>Server: get_event(id)
    Server-->>Client: cleaned cached record
```

## Decisions

1. **Cache instead of lookup.** The reviewed docs describe no REST resource for a single event.
2. **Explicit refresh.** The model can see how data got there, and no background polling runs.
3. **Cursor moves after a page is cached.** The cache and cursor are both in memory, so they reset together.
4. **Narrow tools.** No generic "call any URL" tool.
5. **stderr for logs.** stdout carries the protocol.
