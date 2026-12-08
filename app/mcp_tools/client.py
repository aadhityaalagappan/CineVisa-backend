
"""MCP client for CineVisa's hybrid retrieval service."""

import asyncio
import json
import os

from dotenv import load_dotenv

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.schemas.models import Movie, UserIntent


load_dotenv()

MCP_SERVER_URL = os.getenv(
    "CINEVISA_MCP_URL",
    "http://127.0.0.1:8001/mcp",
)


async def fetch_movies_via_mcp_async(
    intent: UserIntent,
    limit: int = 150,
) -> list[Movie]:
    """
    Connect to the MCP server, invoke the hybrid
    retrieval tool, and return validated Movie objects.
    """

    async with streamable_http_client(
        MCP_SERVER_URL
    ) as (read_stream, write_stream, _):

        async with ClientSession(
            read_stream,
            write_stream,
        ) as session:

            # Establish the MCP protocol session.
            await session.initialize()

            # Invoke the registered server tool.
            result = await session.call_tool(
                "fetch_hybrid_movies",
                arguments={
                    "intent": intent.model_dump(
                        mode="json"
                    ),
                    "limit": limit,
                },
            )

            if result.isError:
                details = "MCP tool returned an error"

                if result.content:
                    details = " ".join(
                        getattr(item, "text", "")
                        for item in result.content
                    ).strip() or details

                raise RuntimeError(details)

            # Our server returns a JSON string.
            # FastMCP may also expose structuredContent,
            # so support either response representation.
            payload = None

            if result.structuredContent:
                structured = result.structuredContent

                if "movies" in structured:
                    payload = structured
                elif "result" in structured:
                    raw = structured["result"]
                    payload = (
                        json.loads(raw)
                        if isinstance(raw, str)
                        else raw
                    )

            if payload is None:
                text_parts = [
                    item.text
                    for item in result.content
                    if getattr(item, "type", None) == "text"
                ]

                if not text_parts:
                    raise RuntimeError(
                        "MCP server returned no movie data."
                    )

                payload = json.loads(text_parts[0])

            if not isinstance(payload, dict):
                raise RuntimeError(
                    "Unexpected MCP response format."
                )

            records = payload.get("movies")

            if not isinstance(records, list):
                raise RuntimeError(
                    "MCP response is missing movies."
                )

            return [
                Movie.model_validate(record)
                for record in records
            ]


def fetch_movies_via_mcp(
    intent: UserIntent,
    limit: int = 150,
) -> list[Movie]:
    """
    Synchronous adapter for CineVisa's existing
    synchronous LangGraph retrieval node.

    Use only from a synchronous execution context.
    """
    return asyncio.run(
        fetch_movies_via_mcp_async(
            intent,
            limit,
        )
    )
