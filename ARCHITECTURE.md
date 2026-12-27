# Architecture

    Browser  -> /api/chat -> agent.py (LLM + MCP client) -> /mcp
    Claude / Cursor / Inspector -------------------------> /mcp
    /mcp (server.py, bearer token per user) -> core.py -> SQLite

| File | Role |
|---|---|
| core.py | Commerce logic: search, ETA, cart, preview, orders, guardrails |
| server.py | MCP tools, REST routes for auth, cart and chat |
| agent.py | Tool-calling loop for any OpenAI-compatible model |
| index.html | Sign up, log in, chat, tool trace, live cart |

## Order flow
search_restaurants -> add_to_cart -> preview_order -> user says yes -> place_order -> track_order

## Key decisions
- **Guardrails in code.** Diet and allergens are checked in core.py, so a model cannot override them.
- **Confirmation id.** Tied to one user and one cart, single use, expires in 5 minutes. Orders above ₹2000 need a second confirmation.
- **No place_order for Genie's model.** The server code places the order after the user types yes.
- **Prompt injection.** Restaurant descriptions are never returned by any tool.
- **Ask or act.** The prompt asks one question only when there is nothing to search for.

## Data model
users, tokens, cart, previews, orders (SQLite). Restaurants and dishes are loaded from data/ into memory.

## Trade-offs
SQLite and in-memory chat history keep setup small but do not survive a redeploy or scale past one instance.
