
"""Dynamic Wikidata retrieval for CineVisa."""

import re
import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.schemas.models import Movie, UserIntent


SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"
SEARCH_ENDPOINT = "https://www.wikidata.org/w/api.php"

FILM = "Q11424"
TV_SERIES = "Q5398426"


def normalize(value):
    return str(value or "").strip().casefold()


def normalize_language(value):
    """Match Wikidata labels like 'Korean language' to 'Korean'."""
    label = normalize(value)
    label = label[:-9].strip() if label.endswith(" language") else label
    return {"mandarin": "chinese", "mandarin chinese": "chinese", "zh": "chinese", "farsi": "persian"}.get(label, label)


def values(obj, field):
    """Read a scalar/list field from a model, mapping, or None."""
    if obj is None:
        return []
    value = obj.get(field) if isinstance(obj, dict) else getattr(obj, field, None)
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def text_match_score(phrase, text):
    phrase = normalize(phrase)
    text = normalize(text)

    if not phrase:
        return 0.0

    if phrase in text:
        return 1.0

    words = set(re.findall(r"\w+", phrase))
    text_words = set(re.findall(r"\w+", text))

    return (
        len(words & text_words) / len(words)
        if words else 0.0
    )


def requested_genres(intent):
    return values(intent, "desired_genres")


def relevance_score(movie, intent, taste):
    genres = " ".join(movie.genres or [])

    metadata = " ".join([
        movie.title,
        movie.overview or "",
        genres,
        *(movie.story_traits or []),
    ])

    score = 0.0

    for genre in requested_genres(intent):
        score += 12 * text_match_score(genre, genres)

    for trait in values(intent, "desired_traits"):
        score += 5 * text_match_score(trait, metadata)

    for trait in values(intent, "must_have"):
        score += 8 * text_match_score(trait, metadata)

    for trait in values(intent, "nice_to_have"):
        score += 2 * text_match_score(trait, metadata)

    for mood in values(intent, "mood_or_tone"):
        score += 2 * text_match_score(mood, metadata)

    for trait in values(taste, "liked_traits"):
        score += 2 * text_match_score(trait, metadata)

    for trait in values(taste, "disliked_traits"):
        score -= 2 * text_match_score(trait, metadata)

    for trait in values(intent, "excluded_traits"):
        score -= 10 * text_match_score(trait, metadata)

    for trait in values(intent, "avoid_this_time"):
        score -= 10 * text_match_score(trait, metadata)

    return round(score, 3)


class WikidataRetriever:

    def __init__(self, timeout=30, session=None):
        self.timeout = timeout
        self.session = session or requests.Session()

        retry = Retry(
            total=2,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            respect_retry_after_header=True,
        )

        self.session.mount(
            "https://",
            HTTPAdapter(max_retries=retry),
        )

        self.session.headers.update({
            "User-Agent": (
                "CineVisaEducationalDemo/0.4 "
                "(contact: alagappan.aa@northeastern.edu)"
            ),
            "Accept": "application/json",
        })

        self.entity_cache = {}  

    def _get_json(self, url, params):
        response = self.session.get(
            url,
            params=params,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def search_entity(self, name, entity_type=None):
        """
        Resolve any language or genre name dynamically.

        Returns a QID or None.
        """
        key = (normalize(name), entity_type)

        if key in self.entity_cache:
            return self.entity_cache[key]

        data = self._get_json(
            SEARCH_ENDPOINT,
            {
                "action": "wbsearchentities",
                "search": name,
                "language": "en",
                "type": "item",
                "limit": 20,
                "format": "json",
            },
        )

        candidates = data.get("search", [])

        for candidate in candidates:
            qid = candidate.get("id", "")
            label = normalize(candidate.get("label"))

            if not re.fullmatch(r"Q[1-9]\d*", qid):
                continue

            if label != normalize(name):
                continue

            if self._is_valid_entity(qid, entity_type):
                self.entity_cache[key] = qid
                return qid

        self.entity_cache[key] = None
        return None

    def _is_valid_entity(self, qid, entity_type):
        """
        Check whether the candidate has the expected
        kind of Wikidata usage.

        This is a heuristic, not a complete ontology
        validation for every possible language/genre.
        """
        if entity_type == "language":
            query = f"""
            ASK {{
                ?work wdt:P364 wd:{qid} .
            }}
            """
        elif entity_type == "genre":
            query = f"""
            ASK {{
                ?work wdt:P136 wd:{qid} .
            }}
            """
        else:
            return True

        data = self._get_json(
            SPARQL_ENDPOINT,
            {
                "query": query,
                "format": "json",
            },
        )

        return bool(data.get("boolean", False))

    def resolve_entities(self, names, entity_type):
        resolved = set()
        unresolved = []

        for name in names:
            qid = self.search_entity(
                name,
                entity_type,
            )

            if qid:
                resolved.add(qid)
            else:
                unresolved.append(name)

        return resolved, unresolved

    def fetch(self, intent: UserIntent, limit=150):
        """
        Retrieve movies/series for any resolvable
        language, then enrich their metadata.

        Genre relevance is handled by ranking rather
        than restricting discovery to one genre.
        """
        requested_languages = values(
            intent,
            "preferred_languages",
        )

        languages, unresolved = self.resolve_entities(
            requested_languages,
            "language",
        )

        if unresolved:
            raise ValueError(
                "Could not resolve requested languages: "
                + ", ".join(unresolved)
            )

        content_format = getattr(
            intent,
            "content_format",
            "either",
        )

        if content_format == "movie":
            kinds = [FILM]
        elif content_format == "series":
            kinds = [TV_SERIES]
        else:
            kinds = [FILM, TV_SERIES]

        kind_values = " ".join(
            f"wd:{kind}" for kind in kinds
        )

        language_clause = ""

        if languages:
            language_values = " ".join(
                f"wd:{qid}" for qid in sorted(languages)
            )

            language_clause = f"""
                VALUES ?requestedLanguage {{
                    {language_values}
                }}
                ?item wdt:P364 ?requestedLanguage .
            """

        safe_limit = max(1, min(int(limit), 200))

        query = f"""
        SELECT ?item ?itemLabel ?description
               ?kind ?episodes
        WHERE {{
            {{
                SELECT DISTINCT ?item ?kind
                WHERE {{
                    VALUES ?kind {{ {kind_values} }}

                    ?item wdt:P31 ?kind .

                    {language_clause}
                }}
                LIMIT {safe_limit}
            }}

            OPTIONAL {{
                ?item schema:description ?description .
                FILTER(LANG(?description) = "en")
            }}

            OPTIONAL {{
                ?item wdt:P1113 ?episodes .
            }}

            SERVICE wikibase:label {{
                bd:serviceParam wikibase:language "en" .
            }}
        }}
        """

        data = self._get_json(
            SPARQL_ENDPOINT,
            {
                "query": query,
                "format": "json",
            },
        )

        rows = data.get(
            "results", {}
        ).get("bindings", [])

        found = {}

        for row in rows:
            url = row.get(
                "item", {}
            ).get("value", "")

            qid = url.rsplit("/", 1)[-1]

            if not re.fullmatch(r"Q[1-9]\d*", qid):
                continue

            identifier = int(qid[1:])

            if identifier in found:
                continue

            title = row.get(
                "itemLabel", {}
            ).get("value", "")

            if not title or title == qid:
                continue

            raw_episodes = row.get(
                "episodes", {}
            ).get("value")

            try:
                episodes = (
                    int(float(raw_episodes))
                    if raw_episodes is not None
                    else None
                )
            except (ValueError, OverflowError):
                episodes = None

            kind_url = row.get(
                "kind", {}
            ).get("value", "")

            found[identifier] = Movie(
                id=identifier,
                title=title,
                country="Unknown",
                language="Unknown",
                genres=[],
                overview=row.get(
                    "description", {}
                ).get("value", ""),
                story_traits=[],
                episode_count=episodes,
                content_type=(
                    "series"
                    if kind_url.endswith(TV_SERIES)
                    else "movie"
                ),
                source_id=qid,
                source_url=url,
                metadata_source="wikidata",
            )

        # Preserve all language values for this fetch, not just the first.
        language_by_id = {}
        self.enrich_metadata(found, language_by_id=language_by_id)

        # Wikidata's SPARQL query already restricts P364 for requested
        # languages. Use the complete enriched language set as a second
        # check instead of rejecting multilingual works arbitrarily.
        requested = {normalize_language(x) for x in requested_languages}
        movies = list(found.values())
        if requested:
            movies = [
                movie for movie in movies
                if requested.intersection(language_by_id.get(movie.id, set()))
            ]
            # Expose the matching language as Movie.language so the
            # existing local filter_and_retrieve() remains compatible.
            for movie in movies:
                matches = requested.intersection(language_by_id[movie.id])
                if normalize_language(movie.language) not in matches:
                    movie.language = sorted(matches)[0]

        return movies

    def enrich_metadata(self, movies, language_by_id=None):
        if not movies:
            return

        identifiers = list(movies)

        for start in range(0, len(identifiers), 40):
            batch = identifiers[start:start + 40]

            qids = " ".join(
                f"wd:Q{identifier}"
                for identifier in batch
            )

            query = f"""
            SELECT ?item ?genreLabel
                   ?langLabel ?countryLabel
            WHERE {{
                VALUES ?item {{ {qids} }}

                OPTIONAL {{
                    ?item wdt:P136 ?genre .
                }}

                OPTIONAL {{
                    ?item wdt:P364 ?lang .
                }}

                OPTIONAL {{
                    ?item wdt:P495 ?country .
                }}

                SERVICE wikibase:label {{
                    bd:serviceParam wikibase:language "en" .
                }}
            }}
            """

            data = self._get_json(
                SPARQL_ENDPOINT,
                {
                    "query": query,
                    "format": "json",
                },
            )

            rows = data.get(
                "results", {}
            ).get("bindings", [])

            for row in rows:
                qid = row.get(
                    "item", {}
                ).get("value", "").rsplit("/", 1)[-1]

                if not re.fullmatch(r"Q[1-9]\d*", qid):
                    continue

                movie = movies.get(int(qid[1:]))

                if movie is None:
                    continue

                genre = row.get(
                    "genreLabel", {}
                ).get("value", "")

                language = row.get(
                    "langLabel", {}
                ).get("value", "")

                country = row.get(
                    "countryLabel", {}
                ).get("value", "")

                if genre and genre not in movie.genres:
                    movie.genres.append(genre)

                if language:
                    if language_by_id is not None:
                        language_by_id.setdefault(movie.id, set()).add(
                            normalize_language(language)
                        )
                    if movie.language == "Unknown":
                        movie.language = language

                if (
                    country
                    and movie.country == "Unknown"
                ):
                    movie.country = country


def filter_and_retrieve(
    movies: list[Movie],
    intent: UserIntent,
    taste,
    top_k=30,
) -> list[Movie]:

    preferred = {
        normalize_language(x)
        for x in values(intent, "preferred_languages")
    }

    excluded = {
        normalize_language(x)
        for x in values(intent, "excluded_languages")
    }

    favorites = {
        normalize(x)
        for x in values(taste, "favorite_titles")
    }

    content_format = getattr(
        intent,
        "content_format",
        "either",
    )

    max_episodes = getattr(
        intent,
        "max_episodes",
        None,
    )

    ranked = []

    for index, movie in enumerate(movies):
        language = normalize_language(movie.language)

        if (
            content_format in ("movie", "series")
            and movie.content_type != content_format
        ):
            continue

        if preferred and language not in preferred:
            continue

        if language in excluded:
            continue

        if max_episodes is not None:
            if (
                movie.episode_count is None
                or movie.episode_count > max_episodes
            ):
                continue

        if normalize(movie.title) in favorites or normalize(movie.title) in {normalize(x) for x in intent.reference_titles} or normalize(movie.original_title or "") in {normalize(x) for x in intent.reference_titles}:
            continue

        genres = requested_genres(intent)
        if genres and not all(any(normalize(g) == normalize(actual) or normalize(g) in re.split(r"[ &/]+", normalize(actual)) for actual in movie.genres) for g in genres):
            continue
        if normalize(movie.title) in {normalize(x) for x in values(taste, "disliked_titles")}:
            continue
        score = relevance_score(
            movie,
            intent,
            taste,
        )

        ranked.append((score + 30 * (movie.retrieval_score or 0), index, movie))

    ranked.sort(
        key=lambda item: (-item[0], item[1])
    )

    from app.retrieval.semantic_retriever import diversify
    return diversify([movie for _, _, movie in ranked], top_k)
