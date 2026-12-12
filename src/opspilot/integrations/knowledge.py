"""Knowledge-base retrieval with BM25.

Small, dependency-free and explainable: for a few hundred articles it is as good as a vector
index, and every hit can be traced to the words that matched. Swap in embeddings behind
`search()` when the corpus grows.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from opspilot.core import db

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "is", "it", "my", "i",
    "we", "you", "be", "can", "with", "was", "are", "do", "how", "what", "when", "this",
}


def tokenize(text: str) -> list[str]:
    words = [w for w in _WORD.findall(text.lower()) if w not in _STOP]
    # Light stemming so "refunds"/"refund" and "damaged"/"damage" match.
    return [re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w for w in words]


def search(query: str, limit: int = 3, k1: float = 1.5, b: float = 0.75) -> list[dict]:
    articles = db.query("SELECT id, title, body, tags FROM kb_articles")
    docs = [tokenize(f"{a['title']} {a['title']} {a['tags']} {a['body']}") for a in articles]
    if not docs:
        return []
    avg_len = sum(len(d) for d in docs) / len(docs)
    doc_freq = Counter(term for d in docs for term in set(d))
    terms = tokenize(query)
    scored = []
    for article, doc in zip(articles, docs, strict=True):
        counts = Counter(doc)
        score = 0.0
        for term in terms:
            if term not in counts:
                continue
            idf = math.log(1 + (len(docs) - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            tf = counts[term]
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(doc) / avg_len))
        if score > 0:
            scored.append({**article, "score": round(score, 3)})
    scored.sort(key=lambda a: a["score"], reverse=True)
    return scored[:limit]
