
"""CineVisa MCP server for TMDB/Wikidata movie retrieval."""

import json
import logging
import os

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from app.retrieval.hybrid_retriever import HybridMovieRetriever
from app.schemas.models import UserIntent


load_dotenv()

logger = logging.getLogger("cinevisa.mcp.server")

# Run separately from FastAPI on port 8001.
mcp = FastMCP(
    "CineVisa Movie Tools",
     host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("PORT", "8001")),
    streamable_http_path="/mcp",
)

retriever = HybridMovieRetriever()


@mcp.tool()
def fetch_hybrid_movies(
    intent: dict,
    limit: int = 150,
) -> str:
    """
    Retrieve real movie and television-series records
    from TMDB/Wikidata.

    Args:
        intent:
            Structured UserIntent fields, including
            preferred_languages and content_format.

        limit:
            Maximum number of titles to request.
            Allowed range: 1 to 200.

    Returns:
        A JSON string containing retrieved Movie records
        and their source metadata.

    This tool does not perform user-specific Taste DNA
    ranking. That happens inside the LangGraph workflow.
    """

    try:
        validated_intent = UserIntent.model_validate(intent)

        safe_limit = max(1, min(int(limit), 300))

        logger.info(
            "MCP retrieval started: languages=%s, format=%s",
            validated_intent.preferred_languages,
            validated_intent.content_format,
        )

        movies = retriever.fetch(
            validated_intent,
            limit=safe_limit,
        )

        logger.info(
            "MCP retrieval completed: %d titles",
            len(movies),
        )

        return json.dumps({
            "movies": [
                movie.model_dump(mode="json")
                for movie in movies
            ],
            "count": len(movies),
            "source": "hybrid",
        })

    except Exception:
        logger.exception("MCP TMDB/Wikidata retrieval failed")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    logger.info(
        "Starting CineVisa MCP server at "
        "http://127.0.0.1:8001/mcp"
    )

    mcp.run(transport="streamable-http")
