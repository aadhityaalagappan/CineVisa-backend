"""LangGraph nodes for the CineVisa workflow (MCP-enabled retrieval)."""

import logging

from app.agents.taste_agent import analyse_taste
from app.agents.intent_agent import extract_user_intent
from app.agents.discovery_agent import discover_movies
from app.agents.similarity_agent import rank_movies
from app.agents.feedback_agent import update_taste
from app.workflow.state import CineVisaState
from app.workflow.tools import load_taste_tool, save_taste_tool
from app.mcp_tools.client import fetch_movies_via_mcp
from app.retrieval.wikidata_retriever import filter_and_retrieve

logger = logging.getLogger(__name__)


def add_trace(state, event):
    """Return only the new event: CineVisaState.trace uses operator.add."""
    return [event]


def fail(state, stage, exc):
    logger.exception("%s failed", stage)
    return {
        "status": "error",
        "error": f"{stage}: {type(exc).__name__}",
        "response": (
            f"I couldn't complete the {stage.lower()} "
            "operation. Please try again."
        ),
        "trace": add_trace(state, f"{stage}: failed"),
    }


# 1. LOAD USER PROFILE

def load_profile_node(state: CineVisaState):
    try:
        taste = load_taste_tool(state["user_id"])
        return {
            "taste": taste,
            "status": "running",
            "trace": add_trace(state, "Loaded persistent Taste DNA"),
        }
    except Exception as exc:
        return fail(state, "Load profile", exc)


# 2. CREATE OR REPLACE TASTE DNA

def taste_node(state: CineVisaState):
    try:
        taste = analyse_taste(state["message"])
        save_taste_tool(state["user_id"], taste)
        return {
            "taste": taste,
            "status": "success",
            "response": (
                "Your Taste DNA has been saved. "
                "You can now ask for recommendations."
            ),
            "trace": add_trace(state, "Taste Agent -> SQLite save"),
        }
    except Exception as exc:
        return fail(state, "Taste Agent", exc)


# 3. EXTRACT USER INTENT

def intent_node(state: CineVisaState):
    try:
        intent = extract_user_intent(
            state["message"],
            session_context=state.get("session_context", []),
        )
        if not intent.reference_titles and not intent.desired_traits and not intent.desired_genres and state.get("taste"):
            intent.desired_traits = list(state["taste"].liked_traits)
        logger.info(
            "Intent constraints: languages=%s format=%s",
            getattr(intent, "preferred_languages", []),
            getattr(intent, "content_format", "either"),
        )
        return {
            "intent": intent,
            "trace": add_trace(state, "Intent Agent extracted constraints"),
        }
    except Exception as exc:
        return fail(state, "Intent Agent", exc)


# 4. WIKIDATA RETRIEVAL THROUGH MCP

def retrieval_node(state: CineVisaState):
    try:
        intent = state["intent"]
        taste = state.get("taste")

        # This is a real MCP client call, not a direct retriever import.
        catalog = fetch_movies_via_mcp(intent=intent, limit=250)

        from app.memory.passport import excluded_ids
        blocked = excluded_ids(state["user_id"], state["session_id"])
        catalog = [m for m in catalog if str(m.id) not in blocked]

        # Preserve existing filtering and personalized ranking locally.
        retrieved = filter_and_retrieve(
            movies=catalog,
            intent=intent,
            taste=taste,
            top_k=60,
        )
        # Avoid repeats within the recent conversation when alternatives exist.
        history = " ".join(str(x.get("content", "")) for x in state.get("session_context", []) if x.get("role") == "assistant").casefold()
        fresh = [m for m in retrieved if m.title.casefold() not in history]
        if any(word in state["message"].casefold() for word in ("more", "different recommendations", "another", "fresh")):
            from app.memory.passport import history as past_history
            old_ids = {r["movie"]["id"] for h in past_history(state["user_id"]) for r in h["recommendations"]}
            retrieved = [m for m in fresh if m.id not in old_ids]
        logger.info(
            "MCP hybrid retrieval: fetched=%d retained=%d",
            len(catalog), len(retrieved),
        )
        return {
            "catalog": catalog,
            "retrieved": retrieved,
            "trace": add_trace(
                state,
                f"MCP hybrid retrieval: {len(catalog)} fetched, "
                f"{len(retrieved)} retained",
            ),
        }
    except Exception as exc:
        return fail(state, "MCP hybrid retrieval retrieval", exc)


# 5. DISCOVERY AGENT

def discovery_node(state: CineVisaState):
    try:
        eligible_movies = state.get("retrieved", [])
        discovery, candidates = discover_movies(
            state["taste"],
            state["intent"],
            catalog=eligible_movies,
        )
        eligible_by_id = {movie.id: movie for movie in eligible_movies}
        seen = set()
        validated_candidates = []
        for candidate in candidates:
            movie_id = candidate.id
            if movie_id not in eligible_by_id or movie_id in seen:
                continue
            # Use original filtered record, not agent-generated metadata.
            validated_candidates.append(eligible_by_id[movie_id])
            seen.add(movie_id)
        return {
            "discovery": discovery,
            "candidates": validated_candidates,
            "trace": add_trace(
                state,
                f"Discovery Agent selected {len(validated_candidates)} candidates",
            ),
        }
    except Exception as exc:
        return fail(state, "Discovery Agent", exc)


# 6. SIMILARITY AGENT

def similarity_node(state: CineVisaState):
    try:
        eligible_by_id = {
            movie.id: movie for movie in state.get("retrieved", [])
        }
        candidates = [
            eligible_by_id[movie.id]
            for movie in state.get("candidates", [])
            if movie.id in eligible_by_id
        ]
        if not candidates:
            return {
                "recommendations": [],
                "trace": add_trace(state, "No eligible similarity candidates"),
            }

        ranked = rank_movies(state["taste"], state["intent"], candidates)
        movie_by_id = {movie.id: movie for movie in candidates}
        recommendations = []
        seen = set()
        for match in ranked.recommendations:
            movie_id = match.movie_id
            if movie_id not in movie_by_id or movie_id in seen:
                continue
            movie = movie_by_id[movie_id]
            recommendations.append({
                "movie": movie.model_dump(mode="json"),
                "match": match.model_dump(mode="json"),
            })
            seen.add(movie_id)
            if len(recommendations) == 8:
                break
        return {
            "ranked": ranked,
            "recommendations": recommendations,
            "trace": add_trace(
                state,
                f"Similarity Agent ranked {len(recommendations)} recommendations",
            ),
        }
    except Exception as exc:
        return fail(state, "Similarity Agent", exc)


# 7. FEEDBACK AGENT

def feedback_node(state: CineVisaState):
    try:
        result = update_taste(state["taste"], state["message"])
        updated_taste = result.updated_taste
        save_taste_tool(state["user_id"], updated_taste)
        return {
            "taste": updated_taste,
            "feedback_result": result,
            "status": "success",
            "response": "I've updated your Taste DNA based on your feedback.",
            "trace": add_trace(state, "Feedback Agent -> SQLite update"),
        }
    except Exception as exc:
        return fail(state, "Feedback Agent", exc)


# 8. RESPONSE GENERATION

def response_node(state: CineVisaState):
    if state.get("status") in (
        "error", "success", "needs_clarification", "needs_profile"
    ):
        return {"trace": add_trace(state, "Response finalized")}

    recommendations = state.get("recommendations", [])
    if not recommendations:
        return {
            "status": "no_results",
            "response": (
                "I couldn't find suitable titles for those constraints. "
                "Try another genre or relax the language or episode limit."
            ),
            "trace": add_trace(state, "No-results response"),
        }

    titles = [item["movie"]["title"] for item in recommendations]
    return {
        "status": "success",
        "response": "Here are my recommendations: " + ", ".join(titles) + ".",
        "trace": add_trace(state, "Final recommendations prepared"),
    }


# 9. MISSING PROFILE

def missing_profile_node(state: CineVisaState):
    return {
        "status": "needs_profile",
        "response": (
            "Please create your Taste DNA first using the Taste Setup tab."
        ),
        "trace": add_trace(state, "Missing Taste DNA -> setup required"),
    }
