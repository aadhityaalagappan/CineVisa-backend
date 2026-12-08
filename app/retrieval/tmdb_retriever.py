
"""TMDB discovery for movies and TV series."""

import os
import re
import unicodedata

import requests
from dotenv import load_dotenv

from app.schemas.models import Movie, UserIntent

load_dotenv()

BASE_URL = "https://api.themoviedb.org/3"


def normalize(value):
    value = unicodedata.normalize("NFKD", str(value))
    return "".join(
        ch for ch in value.casefold().strip()
        if not unicodedata.combining(ch)
    )


class TMDBRetriever:

    def __init__(self, timeout=20, session=None):
        api_key = os.getenv("TMDB_API_KEY")
        if not api_key:
            raise ValueError("TMDB_API_KEY is missing")

        self.api_key = api_key
        self.timeout = timeout
        self.session = session or requests.Session()

        self.languages = None
        self.genres = {}

    def get(self, path, params=None):
        params = dict(params or {})
        params["api_key"] = self.api_key

        response = self.session.get(
            BASE_URL + path,
            params=params,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def load_languages(self):
        if self.languages is not None:
            return self.languages

        records = self.get(
            "/configuration/languages"
        )

        mapping = {}

        for item in records:
            code = item.get("iso_639_1")
            if not code:
                continue

            for name in (
                code,
                item.get("english_name"),
                item.get("name"),
            ):
                if name:
                    mapping[normalize(name)] = code

        self.language_names = {item["iso_639_1"]: item.get("english_name") or item["iso_639_1"] for item in records if item.get("iso_639_1")}
        self.languages = mapping
        return mapping

    def resolve_languages(self, names):
        catalog = self.load_languages()
        codes = []

        for name in names or []:
            code = catalog.get({"mandarin":"zh", "chinese":"zh", "farsi":"fa"}.get(normalize(name), normalize(name)))
            if code and code not in codes:
                codes.append(code)

        return codes

    def load_genres(self, media_type):
        if media_type in self.genres:
            return self.genres[media_type]

        data = self.get(
            f"/genre/{media_type}/list",
            {"language": "en-US"}
        )

        genres = data.get("genres", [])
        self.genres[media_type] = {
            normalize(g["name"]): g["id"]
            for g in genres
        }

        return self.genres[media_type]

    def resolve_genres(self, names, media_type):
        catalog = self.load_genres(media_type)
        result = []

        for name in names or []:
            key = normalize(name)
            genre_id = catalog.get(key)
            if genre_id is None:
                genre_id = next((v for k, v in catalog.items() if key in re.split(r"[ &/]+", k)), None)

            if genre_id and genre_id not in result:
                result.append(genre_id)

        return result

    def to_movie(self, item, media_type):
        tmdb_id = item["id"]

        genre_catalog = self.load_genres(media_type)
        genre_by_id = {
            value: key.title()
            for key, value in genre_catalog.items()
        }

        genres = [
            genre_by_id[genre_id]
            for genre_id in (item.get("genre_ids") or [g["id"] for g in item.get("genres", [])])
            if genre_id in genre_by_id
        ]

        title = (
            item.get("title")
            or item.get("name")
            or item.get("original_title")
            or item.get("original_name")
            or "Untitled"
        )

        original_title = (
            item.get("original_title")
            or item.get("original_name")
        )

        language_code = item.get(
            "original_language", ""
        )

        language_names = {
            value: key
            for key, value in self.load_languages().items()
            if len(key) > 2
        }

        poster = item.get("poster_path")

        return Movie(
            id=tmdb_id,
            title=title,
            original_title=original_title,
            country=(
                ", ".join(item.get("origin_country", []))
                or "Unknown"
            ),
            language=self.language_names.get(language_code, language_code) or "Unknown",
            original_language=language_code,
            genres=genres,
            overview=item.get("overview") or "",
            story_traits=[k["name"] for k in (item.get("keywords", {}).get("results") or item.get("keywords", {}).get("keywords") or []) if k.get("name")],
            episode_count=item.get("number_of_episodes"),
            content_type=(
                "series" if media_type == "tv"
                else "movie"
            ),
            source_id=f"tmdb:{media_type}:{tmdb_id}",
            source_url=(
                f"https://www.themoviedb.org/"
                f"{media_type}/{tmdb_id}"
            ),
            metadata_source="tmdb",
            tmdb_id=tmdb_id,
            release_date=(
                item.get("release_date")
                or item.get("first_air_date")
            ),
            rating=item.get("vote_average"),
            popularity=item.get("popularity"),
            poster_url=(
                f"https://image.tmdb.org/t/p/w500{poster}"
                if poster else None
            ),
        )

    def fetch(self, intent: UserIntent, limit=80):
        formats = (
            ["movie"] if intent.content_format == "movie"
            else ["tv"] if intent.content_format == "series"
            else ["movie", "tv"]
        )

        languages = self.resolve_languages(
            intent.preferred_languages
        )

        genres = getattr(
            intent, "desired_genres", []
        ) or []
        if intent.preferred_languages and not languages:
            return []

        titles = list(dict.fromkeys(intent.reference_titles + intent.search_titles))
        results = {}
        references = []

        def add(items, media_type):
            for item in items:
                if not item.get("id"):
                    continue
                key = (media_type, item["id"])
                if key not in results:
                    movie = self.to_movie(item, media_type)
                    if languages and movie.original_language not in languages:
                        continue
                    results[key] = movie

        for title in titles[:3]:
            for media_type in formats:
                hits = self.get(f"/search/{media_type}", {"query": title, "include_adult": "false"}).get("results", [])
                exact = next((h for h in hits if any(normalize(h.get(k, "")) == normalize(title) for k in ("name", "title", "original_name", "original_title"))), None)
                if exact is None:
                    # Alternate title lookup for translated names, only accept exact alias.
                    for hit in hits[:4]:
                        try:
                            aliases = self.get(f"/{media_type}/{hit['id']}/alternative_titles")
                            if any(normalize(a.get("title", "")) == normalize(title) for a in aliases.get("titles", aliases.get("results", []))):
                                exact = hit; break
                        except requests.RequestException:
                            continue
                if exact is None:
                    continue
                detail = self.get(f"/{media_type}/{exact['id']}", {"append_to_response": "keywords"})
                reference = self.to_movie(detail, media_type)
                references.append(reference)
                for endpoint in ("recommendations", "similar"):
                    for page in (1, 2, 3):
                        try:
                            add(self.get(f"/{media_type}/{exact['id']}/{endpoint}", {"page": page}).get("results", []), media_type)
                        except requests.RequestException:
                            break
        for media_type in formats:
            genre_ids = self.resolve_genres(genres, media_type)
            if not genre_ids:
                genre_ids = self.resolve_genres([g for r in references for g in r.genres], media_type)
            language_filters = languages or list(dict.fromkeys([r.original_language for r in references if r.original_language] + ["ko", "es", "tr", "ja", "fr", "zh", "hi", "ta", "en", "de", "pt", "ar"]))
            for page, sort in ((1, "popularity.desc"), (1, "vote_average.desc"), (2, "vote_average.desc"), (3, "vote_average.desc")):
                for code in language_filters:
                    params = {"page": page, "sort_by": sort, "vote_count.gte": 20, "include_adult": "false", "with_original_language": code}
                    if genre_ids:
                        params["with_genres"] = "|".join(map(str, genre_ids))
                    try:
                        add(self.get(f"/discover/{media_type}", params).get("results", []), media_type)
                    except requests.RequestException:
                        continue

        ref_keys = {(r.content_type, r.tmdb_id) for r in references}
        ref_languages = {r.original_language for r in references}
        pool = [m for m in results.values() if (m.content_type, m.tmdb_id) not in ref_keys and (intent.language_relation == "any" or (bool(ref_languages) and ((m.original_language in ref_languages) == (intent.language_relation == "same"))))]
        from app.retrieval.semantic_retriever import semantic_rank, diversify
        # Avoid embedding empty descriptions when richer evidence exists.
        pool = [m for m in pool if m.overview.strip()]
        pool = semantic_rank(pool, intent, references)
        results = {m.source_id: m for m in diversify(pool, limit)}
        movies = list(results.values())[:limit]
        if intent.max_episodes is not None:
            for movie in movies:
                if movie.content_type == "series":
                    try:
                        detail = self.get(f"/tv/{movie.tmdb_id}")
                        movie.episode_count = detail.get("number_of_episodes")
                    except requests.RequestException:
                        pass
        return movies

    def get_external_ids(self, movie):
        media_type = (
            "tv" if movie.content_type == "series"
            else "movie"
        )

        return self.get(
            f"/{media_type}/{movie.tmdb_id}/external_ids"
        )

    def find_by_wikidata(self, qid):
        data = self.get(
            f"/find/{qid}",
            {"external_source": "wikidata_id"}
        )

        movies = [
            self.to_movie(item, "movie")
            for item in data.get("movie_results", [])
        ]

        series = [
            self.to_movie(item, "tv")
            for item in data.get("tv_results", [])
        ]

        return movies + series
