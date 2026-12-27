# Twiggy Genie
Order food from any MCP-capable assistant or Twiggy's own web chat. See [ARCHITECTURE.md](ARCHITECTURE.md).

**Live demo:** ADD_YOUR_LIVE_URL (MCP endpoint: `/mcp`)

## Run
    pip install -r requirements.txt
    export LLM_API_KEY=...   # Groq by default; set LLM_URL and LLM_MODEL for another provider
    python server.py         # http://localhost:8000
    python smoke_test.py
    python evals.py

## Test token and MCP
    curl -X POST localhost:8000/api/eval/token -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
MCP Inspector (`npx @modelcontextprotocol/inspector`): Streamable HTTP, URL `http://localhost:8000/mcp`, header `Authorization: Bearer <token>`.

## Architecture
    Browser -> /api/chat -> agent.py (LLM) -> MCP client -> /mcp (server.py) -> core.py -> SQLite
    Claude / Cursor / Inspector ------------------------> /mcp
- Guardrails are in `core.py`: diet and allergen checks at search, add, preview and place.
- Confirmation ids are per user, single use, expire in 5 minutes and die if the cart changes.
- Restaurant descriptions are never returned, so injected text cannot reach a model.
- Genie's model has no `place_order`; code places the order when the user types yes.

## Limits
- An outside MCP client's model could call preview then place without asking; the server cannot see the user.
- Chat history is in memory; SQLite resets when an ephemeral host redeploys.
- Order status advances by elapsed time. Open/closed uses `is_open`, not opening hours.
- Not built: order memory, live push tracking, voice, group orders.

## Eval results
| Metric | Result |
|---|---|
| Task success | 25/40 (62.5%) |
| Constraint violations | 0 |
| Avg tool calls | 1.50 |
| Avg latency | 5.17 s |
| Avg cost per task (estimate, assumes $0.70 per million tokens) | $0.0018 |

Run on Groq's free plan across three models (gpt-oss-120b, gpt-oss-20b, qwen3.8-27b) because of daily limits, with code fixes made during the run. It is not a single-model benchmark.

Some failures are requests the data cannot satisfy (for example, no safe dessert for test 20), where refusing is correct but the script marks a failure.

One failure examined: test 7 (dairy-free vegetarian dinner under 350) first returned no match. After a search-wording fix and a switch to qwen3.8-27b it passed on a separate debug run. The cause was not isolated, and the table still counts it as failed.
