"""Independent source retrieval, identity linking and conservative enrichment."""
import logging
from app.retrieval.tmdb_retriever import TMDBRetriever, normalize
from app.retrieval.wikidata_retriever import WikidataRetriever

logger = logging.getLogger(__name__)

class HybridMovieRetriever:
    def fetch(self, intent, limit=150):
        records = []
        failures = []
        tmdb = None
        try:
            tmdb = TMDBRetriever()
            records.extend(tmdb.fetch(intent, limit=limit))
        except Exception as exc:
            failures.append('TMDB')
            logger.warning('TMDB retrieval unavailable: %s', type(exc).__name__)
        try:
            wiki = WikidataRetriever()
            wiki_movies = wiki.fetch(intent, limit=limit)
            for movie in wiki_movies:
                movie.wikidata_id = movie.source_id
                if intent.language_relation == "any":
                    records.append(movie)
        except Exception as exc:
            failures.append('Wikidata')
            logger.warning('Wikidata retrieval unavailable: %s', type(exc).__name__)
        if len(failures) == 2:
            raise RuntimeError('Both retrieval sources unavailable')
        # Resolve Wikidata identities against TMDB's explicit external-ID index.
        if tmdb is not None:
            for movie in [m for m in records if m.tmdb_id is not None][:30]:
                try:
                    movie.wikidata_id = tmdb.get_external_ids(movie).get("wikidata_id")
                except Exception:
                    break
        # Merge only exact normalized titles with matching format and language,
        # or explicit source IDs. Ambiguous matches remain separate.
        merged = []
        for movie in records:
            matches = [m for m in merged if m.content_type == movie.content_type and (
                (m.tmdb_id is not None and m.tmdb_id == movie.tmdb_id) or
                (m.wikidata_id and m.wikidata_id == movie.wikidata_id) or
                (normalize(m.title) == normalize(movie.title) and normalize(m.language).removesuffix(' language') == normalize(movie.language).removesuffix(' language') and m.release_date and movie.release_date and m.release_date[:4] == movie.release_date[:4]))]
            if len(matches) == 1:
                m = matches[0]
                m.genres = list(dict.fromkeys(m.genres + movie.genres))
                m.wikidata_id = m.wikidata_id or movie.wikidata_id
                m.episode_count = m.episode_count if m.episode_count is not None else movie.episode_count
                if m.country == 'Unknown': m.country = movie.country
                if m.tmdb_id and m.wikidata_id: m.metadata_source = 'tmdb+wikidata'
            else:
                merged.append(movie)
        # Negative IDs are reserved for TMDB; parity distinguishes film/TV.
        for movie in merged:
            if movie.tmdb_id is not None:
                movie.id = -(2 * movie.tmdb_id + int(movie.content_type == 'series'))
        # Wikidata-only records receive a comparable lexical relevance score.
        from app.retrieval.semantic_retriever import semantic_rank
        unscored = [m for m in merged if m.retrieval_score is None]
        if unscored:
            semantic_rank(unscored, intent, [])
        return merged
