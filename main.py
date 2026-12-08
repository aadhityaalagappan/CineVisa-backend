
"""CineVisa FastAPI application with LangGraph SSE streaming."""

import asyncio
import os
import json
import logging
import time

from threading import Lock
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.memory.store import SessionMemory, edited_taste
from app.memory import passport
from app.workflow.graph import cinevisa_graph
from app.workflow.tools import (
    load_taste_tool,
    delete_taste_tool,
    save_taste_tool,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cinevisa")

app = FastAPI(
    title="CineVisa 4.1",
    description="LangGraph-powered movie discovery with live progress",
    version="4.1.0",
)

allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:3000"
    ).split(",")
    if origin.strip()
]

logger.info("Allowed CORS origins: %s", allowed_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# SHORT-TERM MEMORY
# ---------------------------------------------------------

sessions: dict[tuple[str, str], SessionMemory] = {}
session_lock = Lock()


def get_session(user_id: str, session_id: str):
    key = (user_id, session_id)

    with session_lock:
        if key not in sessions:
            sessions[key] = SessionMemory()

        return sessions[key]


def get_session_context(user_id: str, session_id: str):
    with session_lock:
        return get_session_unlocked(user_id, session_id).context()


def get_session_unlocked(user_id: str, session_id: str):
    key = (user_id, session_id)

    if key not in sessions:
        sessions[key] = SessionMemory()

    return sessions[key]


def save_conversation(body, result):
    if result.get("status") == "error":
        return

    if body.action == "recommend" and result.get("status") == "success":
        passport.record(body.user_id, body.message, result.get("recommendations", []))
    with session_lock:
        session = get_session_unlocked(
            body.user_id,
            body.session_id,
        )

        session.add("user", body.message)
        session.add(
            "assistant",
            result.get("response", ""),
        )


# ---------------------------------------------------------
# REQUEST MODELS
# ---------------------------------------------------------

class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1)
    session_id: str = Field(
        default="default",
        min_length=1,
    )
    action: Literal[
        "taste",
        "recommend",
        "feedback",
    ] = "recommend"
    message: str = Field(min_length=1)


class TasteRequest(BaseModel):
    user_id: str
    text: str


class RecommendRequest(BaseModel):
    user_id: str
    session_id: str = "default"
    request: str


class FeedbackRequest(BaseModel):
    user_id: str
    session_id: str = "default"
    feedback: str


# ---------------------------------------------------------
# SHARED RESPONSE FORMATTING
# ---------------------------------------------------------

def serialize(value):
    if value is None:
        return None

    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")

    return value


def format_result(body: ChatRequest, state: dict):
    return {
        "user_id": body.user_id,
        "session_id": body.session_id,
        "action": body.action,
        "status": state.get("status", "error"),
        "response": state.get("response", ""),
        "taste": serialize(state.get("taste")),
        "intent": serialize(state.get("intent")),
        "discovery": serialize(state.get("discovery")),
        "feedback_result": serialize(state.get("feedback_result")),
        "ranked": serialize(state.get("ranked")),
        "recommendations": state.get(
            "recommendations", []
        ),
        "retrieved_count": len(
            state.get("catalog") or []
        ),
        "candidate_count": len(
            state.get("candidates") or []
        ),
        "workflow_trace": state.get("trace", []),
    }


def initial_state(body: ChatRequest):
    return {
        "user_id": body.user_id,
        "session_id": body.session_id,
        "message": body.message,
        "action": body.action,
        "session_context": get_session_context(
            body.user_id,
            body.session_id,
        ),
        "status": "running",
        "trace": [],
    }


# ---------------------------------------------------------
# NORMAL NON-STREAMING EXECUTION
# ---------------------------------------------------------

def execute_workflow(body: ChatRequest):
    try:
        state = cinevisa_graph.invoke(
            initial_state(body)
        )

        result = format_result(body, state)

        save_conversation(body, result)

        return result

    except Exception:
        logger.exception("Workflow execution failed")

        raise HTTPException(
            status_code=500,
            detail="Unexpected workflow failure",
        )


# ---------------------------------------------------------
# AGENT PROGRESS DESCRIPTIONS
# ---------------------------------------------------------

AGENT_MESSAGES = {
    "load_profile": {
        "title": "Taste Memory",
        "start": "Loading your saved movie preferences...",
        "done": "Saved preferences checked.",
    },
    "taste": {
        "title": "Taste Agent",
        "start": "Analyzing your favorite genres and story traits...",
        "done": "Your Taste DNA has been analyzed and saved.",
    },
    "intent": {
        "title": "Intent Agent",
        "start": "Understanding your language, genre and story requirements...",
        "done": "Your viewing requirements have been extracted.",
    },
    "retrieve": {
        "title": "Hybrid Retrieval",
        "start": "Searching TMDB and Wikidata for movies and series...",
        "done": "Movie metadata retrieval finished.",
    },
    "discover": {
        "title": "Discovery Agent",
        "start": "Selecting promising titles from the retrieved catalog...",
        "done": "Candidate discovery completed.",
    },
    "similarity": {
        "title": "Similarity Agent",
        "start": "Comparing candidates with your Taste DNA...",
        "done": "Recommendations have been ranked.",
    },
    "feedback": {
        "title": "Feedback Agent",
        "start": "Understanding what you liked and disliked...",
        "done": "Your preferences have been updated.",
    },
    "missing_profile": {
        "title": "Profile Check",
        "start": "Checking your profile requirements...",
        "done": "Taste DNA setup is required.",
    },
    "clarify": {
        "title": "Clarification",
        "start": "Checking what information is missing...",
        "done": "A clarification question is ready.",
    },
    "respond": {
        "title": "Response",
        "start": "Preparing your CineVisa response...",
        "done": "Response is ready.",
    },
}


def sse_event(event_name: str, payload: dict):
    """Format an SSE message."""
    return (
        f"event: {event_name}\n"
        f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    )


def node_details(node: str, output: dict):
    """Create user-friendly summaries from actual node outputs."""

    if output.get("status") == "error":
        return "This step encountered an error."

    if node == "load_profile":
        return (
            "Existing Taste DNA loaded."
            if output.get("taste") is not None
            else "No saved Taste DNA found."
        )

    if node == "retrieve":
        catalog = output.get("catalog") or []
        retrieved = output.get("retrieved") or []

        return (
            f"Found {len(catalog)} catalog titles; "
            f"retained {len(retrieved)} after filtering."
        )

    if node == "discover":
        candidates = output.get("candidates") or []
        return (
            f"Selected {len(candidates)} candidates "
            "for similarity ranking."
        )

    if node == "similarity":
        recommendations = (
            output.get("recommendations") or []
        )
        return (
            f"Ranked {len(recommendations)} "
            "recommendations."
        )

    return AGENT_MESSAGES.get(
        node, {}
    ).get("done", "Completed.")


# ---------------------------------------------------------
# REAL-TIME STREAMING ENDPOINT
# ---------------------------------------------------------

@app.post("/chat/stream")
async def chat_stream(body: ChatRequest, request: Request):
    state_input = initial_state(body)

    async def generate():
        state = dict(state_input)
        node_started_at = {}
        active_node = None
        started_at = time.perf_counter()

        yield sse_event("connected", {
            "message": "CineVisa workflow started.",
        })

        try:
            # stream_mode="updates" yields the actual
            # state changes produced by each LangGraph node.
            async for chunk in cinevisa_graph.astream(
                state_input,
                stream_mode="updates",
            ):
                if await request.is_disconnected():
                    return

                for node, output in chunk.items():
                    if node not in AGENT_MESSAGES:
                        continue

                    if not isinstance(output, dict):
                        continue

                    # We receive a completed node here.
                    # Emit completion for this node.
                    now = time.perf_counter()

                    if node not in node_started_at:
                        node_started_at[node] = now

                    # Mark the previous anticipated node
                    # as completed only through real output.
                    trace = state.get("trace", []) + output.get("trace", [])
                    state.update(output)
                    state["trace"] = trace

                    duration = round(
                        (now - node_started_at[node]) * 1000
                    )

                    yield sse_event("agent_complete", {
                        "agent": node,
                        "title": AGENT_MESSAGES[node]["title"],
                        "message": node_details(node, output),
                        
                        "failed": (
                            output.get("status") == "error"
                        ),
                    })

                    active_node = node

                # This message is a generic activity update.
                # It does not claim a future node has started.
                yield sse_event("workflow_activity", {
                    "message": "Continuing workflow...",
                })

            result = format_result(body, state)

            save_conversation(body, result)

            yield sse_event("result", result)

            yield sse_event("finished", {
                "duration_ms": round(
                    (time.perf_counter() - started_at) * 1000
                ),
                "status": result["status"],
            })

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("Streaming workflow failed")

            yield sse_event("workflow_error", {
                "message": (
                    "An unexpected workflow error occurred."
                ),
            })

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------
# ENDPOINTS
# ---------------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "ok",
        "application": "CineVisa 4.1",
        "orchestration": "LangGraph",
        "streaming": "SSE",
    }


@app.post("/chat")
def chat(body: ChatRequest):
    return execute_workflow(body)


@app.post("/taste")
def create_taste(body: TasteRequest):
    return execute_workflow(
        ChatRequest(
            user_id=body.user_id,
            action="taste",
            message=body.text,
        )
    )


@app.post("/recommend")
def recommend(body: RecommendRequest):
    return execute_workflow(
        ChatRequest(
            user_id=body.user_id,
            session_id=body.session_id,
            action="recommend",
            message=body.request,
        )
    )


@app.post("/feedback")
def feedback(body: FeedbackRequest):
    return execute_workflow(
        ChatRequest(
            user_id=body.user_id,
            session_id=body.session_id,
            action="feedback",
            message=body.feedback,
        )
    )


@app.get("/taste/{user_id}")
def get_taste(user_id: str):
    taste = load_taste_tool(user_id)

    if taste is None:
        raise HTTPException(
            status_code=404,
            detail="Taste DNA not found.",
        )

    return {
        "user_id": user_id,
        "taste": taste.model_dump(),
    }


class TasteEdit(BaseModel):
    favorite_titles: list[str] = Field(max_length=50)
    disliked_titles: list[str] = Field(max_length=50)
    liked_traits: list[str] = Field(max_length=50)
    disliked_traits: list[str] = Field(max_length=50)


@app.put("/taste/{user_id}")
def edit_taste(user_id: str, body: TasteEdit):
    try:
        taste = edited_taste(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    save_taste_tool(user_id, taste)
    return {"user_id": user_id, "taste": taste.model_dump()}


@app.delete("/users/{user_id}/memory")
def clear_memory(user_id: str):
    delete_taste_tool(user_id)
    passport.clear(user_id)

    with session_lock:
        keys = [
            key for key in sessions
            if key[0] == user_id
        ]

        for key in keys:
            del sessions[key]

    return {
        "user_id": user_id,
        "message": "User memory cleared.",
    }


@app.get("/workflow")
def workflow_info():
    return {
        "orchestrator": "LangGraph",
        "nodes": list(cinevisa_graph.nodes.keys()),
        "description": (
            "Conditional taste, recommendation "
            "and feedback workflows"
        ),
    }


@app.get("/passport/{user_id}")
def get_passport(user_id: str):
    taste = load_taste_tool(user_id)
    collections = []
    if taste:
        for title in taste.favorite_titles[:4]:
            collections.append({"title": f"Beyond {title}", "query": f"Find stories similar to {title} across different languages"})
        for trait in taste.liked_traits[:6]:
            collections.append({"title": trait, "query": f"Recommend titles with {trait} across multiple languages"})
    return {"collections": collections, "history": passport.history(user_id), "watchlist": passport.watchlist(user_id)}

class WatchRequest(BaseModel):
    user_id: str
    movie_id: str
    status: Literal["saved", "watched", "remove"]

@app.post("/watchlist")
def update_watchlist(body: WatchRequest):
    if not passport.save(body.user_id, body.movie_id, body.status):
        raise HTTPException(404, "Recommendation not found in your history")
    return {"watchlist": passport.watchlist(body.user_id)}


class TitleFeedbackRequest(BaseModel):
    user_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    movie_id: str = Field(min_length=1)
    verdict: Literal["Not relevant", "Don't recommend again", "Watched · enjoyed", "Watched · not for me"]

@app.post("/title-feedback")
def title_feedback(body: TitleFeedbackRequest):
    if not any(str(r["movie"]["id"]) == body.movie_id for h in passport.history(body.user_id) for r in h["recommendations"]):
        raise HTTPException(404, "Recommendation not found in your history")
    passport.record_feedback(body.user_id, body.session_id, body.movie_id, body.verdict)
    return {"saved": True}
