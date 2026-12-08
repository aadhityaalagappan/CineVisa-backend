
"""Similarity Agent: rank grounded movie candidates."""

import json

from openai import OpenAI

from app.schemas.models import (
    TasteProfile,
    UserIntent,
    Movie,
    SimilarityResult,
)
from app.prompts.similarity_prompt import SIMILARITY_PROMPT


client = OpenAI()


def rank_movies(
    taste: TasteProfile,
    intent: UserIntent,
    candidates: list[Movie],
    system_prompt: str = SIMILARITY_PROMPT,
) -> SimilarityResult:

    if not candidates:
        return SimilarityResult(
            recommendations=[],
            self_check_passed=True,
        )

    context = {
        "taste": taste.model_dump(),
        "intent": intent.model_dump(),
        "candidates": [
            movie.model_dump()
            for movie in candidates
        ],
    }

    ranking_rules = """
You are the CineVisa Similarity Agent.

Rank ONLY the supplied candidates.

Ranking priorities:
1. Explicit must-have requirements.
2. Current requested genre, language, and format.
3. Current desired story traits and mood.
4. Saved liked and disliked Taste DNA.
5. Overall evidence quality.

Important:
- The current request overrides historical taste
  when they conflict.
- Do not invent movies, genres, plot details,
  pacing, or character development.
- Unknown metadata is not proof of a match.
- Use a score from 0 to 100 as an estimated fit.
- Scores are subjective estimates, not facts.
- Return at most 8 recommendations.
- Use each movie ID only once.
- Explain why each recommendation fits.
- Include caveats when evidence is incomplete.
- Return the best recommendation first.
"""

    response = client.responses.parse(
        model="gpt-4o-mini",
        input=[
            {
                "role": "system",
                "content": (
                    system_prompt
                    + "\n"
                    + ranking_rules
                ),
            },
            {
                "role": "user",
                "content": json.dumps(context),
            },
        ],
        text_format=SimilarityResult,
    )

    result = response.output_parsed

    if result is None:
        raise ValueError(
            "Similarity Agent returned no output."
        )

    allowed = {
        movie.id: movie
        for movie in candidates
    }

    valid_matches = []
    seen = set()

    for recommendation in result.recommendations:

        if recommendation.movie_id not in allowed:
            continue

        if recommendation.movie_id in seen:
            continue

        movie = allowed[recommendation.movie_id]

        # Use the actual retrieved title,
        # not a potentially invented LLM title.
        recommendation.title = movie.title

        valid_matches.append(recommendation)
        seen.add(recommendation.movie_id)

    # Final sort by estimated fit.
    valid_matches.sort(
        key=lambda rec: rec.score,
        reverse=True
    )

    result.recommendations = valid_matches[:8]

    # Make rank numbers match the final ordering.
    for position, recommendation in enumerate(
        result.recommendations,
        start=1
    ):
        recommendation.rank = position

    return result
