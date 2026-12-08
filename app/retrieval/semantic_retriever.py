"""Query-scoped dense retrieval with OpenAI embeddings and lexical fallback."""
import logging
import math
import os
import re
from collections import Counter

logger = logging.getLogger(__name__)

def diversify(movies, limit):
    if limit <= 0:
        return []
    remaining = list(movies)
    selected, counts = [], Counter()
    while remaining and len(selected) < limit:
        # Only trade a few rank positions for diversity, not the entire relevance ordering.
        window = remaining[:8]
        choice = min(range(len(window)), key=lambda i: i + 2 * counts[(window[i].original_language or window[i].language).casefold()])
        movie = remaining.pop(choice)
        selected.append(movie)
        counts[(movie.original_language or movie.language or "unknown").casefold()] += 1
    return selected

def semantic_rank(movies, intent, references):
    if not movies:
        return []
    def describe(m):
        return ' '.join([m.title, m.overview, *m.genres, *m.story_traits])
    query = ' '.join(intent.desired_traits + intent.desired_genres + intent.must_have + intent.nice_to_have + intent.mood_or_tone + [describe(r) for r in references]) or intent.explanation
    docs = [describe(m) for m in movies]
    def tokens(s):
        return Counter(re.findall(r'\w+', s.casefold()))
    q = tokens(query)
    def lexical(doc):
        d = tokens(doc)
        return sum(q[k]*d[k] for k in q) / max(1, math.sqrt(sum(v*v for v in q.values()) * sum(v*v for v in d.values())))
    scores = [lexical(d) for d in docs]
    if os.getenv('CINEVISA_EMBEDDINGS', 'true').lower() == 'true':
        try:
            from openai import OpenAI
            client = OpenAI(timeout=30, max_retries=1)
            vectors = []
            inputs = [query] + docs
            for start in range(0, len(inputs), 64):
                response = client.embeddings.create(model='text-embedding-3-small', input=inputs[start:start+64])
                vectors.extend(x.embedding for x in sorted(response.data, key=lambda x:x.index))
            def cosine(a,b):
                return sum(x*y for x,y in zip(a,b))/max(1e-12, math.sqrt(sum(x*x for x in a)*sum(y*y for y in b)))
            dense = [cosine(vectors[0], v) for v in vectors[1:]]
            scores = [.8*d + .2*l for d,l in zip(dense,scores)]
        except Exception as exc:
            logger.warning('Embedding retrieval unavailable; lexical fallback: %s', type(exc).__name__)
    for movie, score in zip(movies, scores):
        movie.retrieval_score = score
    return sorted(movies, key=lambda m: m.retrieval_score or 0, reverse=True)
