
## Hybrid backend setup
Copy `.env.example` to `.env` and supply your own OpenAI and TMDB API keys (TMDB v3 key). Run `uv sync` with Python 3.12+, then in separate terminals:

```sh
uv run python -m app.mcp_tools.server
uv run uvicorn main:app --port 8000
```

The active LangGraph retrieval node calls `fetch_hybrid_movies` over MCP. TMDB and Wikidata are queried independently; either can fail without stopping the other. Explicit external IDs (first 30 TMDB records) and conservative title/year/language matching merge linked records; unmatched records remain separate. Strict genre, language, format and episode constraints are checked before ranking. TMDB TV genre categories are broader than movie genres; strict filtering may return no results. Unknown metadata is not proof of a match. No ChromaDB/vector index is implemented. This is a local demo: user IDs are not authentication; do not expose publicly without access control. SQLite is recreated locally; original private database and credentials are excluded. Live provider calls and full workflow have not been tested in the packaging environment.

## Retrieval update
Reference-title resolution uses exact normalized TMDB title matches; similar and recommendation endpoints plus paginated multilingual discovery feed query-scoped OpenAI embedding cosine ranking with lexical fallback. No ChromaDB dependency is required. Set `CINEVISA_EMBEDDINGS=false` to disable paid embedding requests. Recent session titles are excluded when fresh alternatives exist. Language diversity is prioritized in candidate retrieval and prompted during agent selection, not guaranteed in final output. Live external API tests are pending.

## V3: Cinema Passport and expanded retrieval

The API keeps the existing chat/SSE endpoints. GET /passport/{user_id} returns Taste-DNA-derived journey prompts, persistent recommendation history and watchlist. POST /watchlist accepts user_id, movie_id (string), status (saved/watched/remove). History and watchlist live in cinevisa_passport.sqlite3 (override CINEVISA_PASSPORT_DB). The memory deletion endpoint also clears passport data. Browser IDs are demo identifiers, not authentication.

Retrieval requests 250 TMDB candidates plus Wikidata results, with up to 60 eligible records, 12 discovery candidates and 8 final matches. Actual counts depend on constraints and evidence. TMDB searches alternative titles, similar/recommended titles and multiple discovery pages per language. Reference keywords enrich semantic ranking. Embeddings remain query-scoped; no vector database required. Diversity is a soft rank adjustment. Explicit requests for more/different results exclude persistent recommendation IDs. Larger retrieval may increase latency and API cost. Run `python -m unittest discover -s tests -p test_passport.py` for local persistence/diversity tests. Live API quality not benchmarked.
