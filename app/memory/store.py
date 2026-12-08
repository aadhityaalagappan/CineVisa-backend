
"""Session memory and persistent Taste DNA."""

import sqlite3

from dataclasses import dataclass, field

from app.schemas.models import TasteProfile

import os
from pathlib import Path


# ---------------------------------------------------------
# SHORT-TERM MEMORY
# ---------------------------------------------------------

@dataclass
class SessionMemory:

    turns: list[dict[str, str]] = field(
        default_factory=list
    )

    def add(self, role: str, content: str):

        self.turns.append({
            "role": role,
            "content": content[:1500],
        })

        self.turns = self.turns[-8:]

    def context(self):
        return list(self.turns)


# ---------------------------------------------------------
# LONG-TERM MEMORY (SQLITE)
# ---------------------------------------------------------

class TasteStore:

    def __init__(
        self,
        db_path=None
    ):

        self.db_path = db_path or os.getenv(
            "CINEVISA_MEMORY_DB",
            "cinevisa_memory.sqlite3"
        )

        Path(self.db_path).parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with sqlite3.connect(self.db_path) as db:

            db.execute(
                "CREATE TABLE IF NOT EXISTS tastes "
                "(user_id TEXT PRIMARY KEY, "
                "payload TEXT NOT NULL)"
            )


    def get(
        self,
        user_id: str
    ) -> TasteProfile | None:

        with sqlite3.connect(self.db_path) as db:

            row = db.execute(
                "SELECT payload FROM tastes "
                "WHERE user_id=?",
                (user_id,)
            ).fetchone()

        return (
            TasteProfile.model_validate_json(row[0])
            if row
            else None
        )

    # -----------------------------------------------------
    # SAVE OR UPDATE TASTE DNA
    # -----------------------------------------------------

    def save(
        self,
        user_id: str,
        taste: TasteProfile
    ):

        with sqlite3.connect(self.db_path) as db:

            db.execute(
                "INSERT INTO tastes(user_id,payload) "
                "VALUES(?,?) "
                "ON CONFLICT(user_id) "
                "DO UPDATE SET payload=excluded.payload",
                (
                    user_id,
                    taste.model_dump_json()
                )
            )

    # -----------------------------------------------------
    # COMPATIBILITY WITH MAIN.PY
    # -----------------------------------------------------

    def put(
        self,
        user_id: str,
        taste: TasteProfile
    ):
        """
        Alias for save().

        Allows main.py to call store.put()
        without changing the existing SQLite logic.
        """
        self.save(user_id, taste)

    # -----------------------------------------------------
    # DELETE TASTE DNA
    # -----------------------------------------------------

    def delete(self, user_id: str):

        with sqlite3.connect(self.db_path) as db:

            db.execute(
                "DELETE FROM tastes WHERE user_id=?",
                (user_id,)
            )


def edited_taste(values: dict) -> TasteProfile:
    """Build an explicit user-edited profile without stale inferred traits."""
    clean = {}
    for key in ("favorite_titles", "disliked_titles", "liked_traits", "disliked_traits"):
        items = []
        seen = set()
        for raw in values[key]:
            item = raw.strip()
            if len(item) > 200:
                raise ValueError("Each preference must be at most 200 characters")
            if item and item.casefold() not in seen:
                items.append(item)
                seen.add(item.casefold())
        clean[key] = items
    for a, b in (("favorite_titles", "disliked_titles"), ("liked_traits", "disliked_traits")):
        if {x.casefold() for x in clean[a]} & {x.casefold() for x in clean[b]}:
            raise ValueError("A preference cannot be both liked and disliked")
    return TasteProfile(**clean, reasoning="Preferences edited directly by you.", self_check_passed=True)
