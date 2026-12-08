
from functools import lru_cache

from app.memory.store import TasteStore
from app.retrieval.hybrid_retriever import HybridMovieRetriever
from app.retrieval.wikidata_retriever import (
    filter_and_retrieve,
)


@lru_cache(maxsize=1)
def get_store() -> TasteStore:
    return TasteStore()


@lru_cache(maxsize=1)
def get_retriever() -> HybridMovieRetriever:
    return HybridMovieRetriever()


def load_taste_tool(user_id: str):
    """Retrieve a user's persistent Taste DNA."""
    return get_store().get(user_id)


def save_taste_tool(user_id: str, taste):
    """Save or update a user's Taste DNA."""
    get_store().save(user_id, taste)
    return True


def delete_taste_tool(user_id: str):
    """Delete a user's persistent Taste DNA."""
    get_store().delete(user_id)
    return True


def search_movies_tool(
    intent,
    taste,
    limit: int = 150,
    top_k: int = 30,
):
    """
    Retrieve movie metadata from Wikidata,
    apply hard constraints, and rank candidates.
    """
    catalog = get_retriever().fetch(
        intent,
        limit=limit,
    )

    retrieved = filter_and_retrieve(
        catalog,
        intent,
        taste,
        top_k=top_k,
    )

    return {
        "catalog": catalog,
        "retrieved": retrieved,
        "retrieved_count": len(catalog),
        "filtered_count": len(retrieved),
    }
