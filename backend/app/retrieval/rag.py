from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

import numpy as np

from app.config import get_settings
from app.data.store import load_policy_docs


TOKEN_RE = re.compile(r"[a-z0-9]+")
RetrievalBackend = Literal["hash_embeddings", "openai_embeddings", "tfidf_fallback"]


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


@dataclass
class RetrievedDoc:
    doc: dict[str, Any]
    score: float
    snippet: str
    backend: RetrievalBackend


def _l2_normalize(vector: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vector)
    if norm <= 0:
        return vector
    return vector / norm


def _hash_embed(tokens: list[str], dim: int = 256) -> np.ndarray:
    """Deterministic dense embedding via feature hashing (works offline, no API).

    Each token contributes a signed unit component into a fixed-dimensional vector.
    This is true embedding vector search (cosine over dense vectors), not keyword filters.
    """
    vector = np.zeros(dim, dtype=float)
    if not tokens:
        return vector
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[idx] += sign
    return _l2_normalize(vector)


class PolicyRetriever:
    """Policy RAG with dense embedding vector search + facility context filtering.

    Primary backend: hashed dense embeddings (offline-safe).
    Optional: OpenAI embeddings when OPENAI_API_KEY is set and embedding_provider=openai.
    Fallback: TF-IDF if embedding scoring yields no hits.
    """

    def __init__(self, docs: list[dict[str, Any]], embedding_dim: int = 256):
        self.docs = docs
        self.embedding_dim = embedding_dim
        self.doc_texts = [self._doc_text(doc) for doc in docs]
        self.doc_tokens = [tokenize(text) for text in self.doc_texts]
        self.settings = get_settings()

        # Dense embedding matrix (primary vector search index)
        self.embedding_matrix = (
            np.vstack([_hash_embed(tokens, embedding_dim) for tokens in self.doc_tokens])
            if docs
            else np.zeros((0, embedding_dim))
        )
        self.backend: RetrievalBackend = "hash_embeddings"

        # Optional OpenAI embeddings override
        if self.settings.openai_api_key and self.settings.embedding_provider == "openai":
            try:
                self.embedding_matrix = self._openai_embed_docs(self.doc_texts)
                self.backend = "openai_embeddings"
            except Exception:
                # Keep hash embeddings; reliability path records fallback via backend field.
                self.backend = "hash_embeddings"

        # TF-IDF fallback index
        self.vocab = sorted({token for tokens in self.doc_tokens for token in tokens})
        self.vocab_index = {token: idx for idx, token in enumerate(self.vocab)}
        self.idf = self._compute_idf()
        self.tfidf_matrix = (
            np.vstack([self._tfidf(tokens) for tokens in self.doc_tokens]) if docs else np.zeros((0, 0))
        )

    @staticmethod
    def _doc_text(doc: dict[str, Any]) -> str:
        parts = [
            doc.get("title", ""),
            doc.get("category", ""),
            doc.get("facility_name") or "",
            doc.get("facility_id") or "",
            doc.get("text", ""),
        ]
        return " ".join(parts)

    def _openai_embed_docs(self, texts: list[str]) -> np.ndarray:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        response = client.embeddings.create(model=self.settings.embedding_model, input=texts)
        vectors = [item.embedding for item in sorted(response.data, key=lambda row: row.index)]
        matrix = np.array(vectors, dtype=float)
        return np.vstack([_l2_normalize(row) for row in matrix])

    def _openai_embed_query(self, query: str) -> np.ndarray:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        response = client.embeddings.create(model=self.settings.embedding_model, input=[query])
        return _l2_normalize(np.array(response.data[0].embedding, dtype=float))

    def _compute_idf(self) -> np.ndarray:
        n_docs = max(len(self.docs), 1)
        idf = np.zeros(len(self.vocab), dtype=float)
        for token, idx in self.vocab_index.items():
            df = sum(1 for tokens in self.doc_tokens if token in tokens)
            idf[idx] = math.log((1 + n_docs) / (1 + df)) + 1.0
        return idf

    def _tfidf(self, tokens: list[str]) -> np.ndarray:
        vector = np.zeros(len(self.vocab), dtype=float)
        if not tokens or not self.vocab:
            return vector
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        length = len(tokens)
        for token, count in counts.items():
            idx = self.vocab_index.get(token)
            if idx is None:
                continue
            vector[idx] = (count / length) * self.idf[idx]
        return _l2_normalize(vector)

    @staticmethod
    def _snippet(text: str, query_tokens: list[str], width: int = 220) -> str:
        lowered = text.lower()
        positions = [lowered.find(token) for token in query_tokens if token in lowered]
        positions = [p for p in positions if p >= 0]
        start = max(0, min(positions) - 40) if positions else 0
        snippet = text[start : start + width].strip()
        if start > 0:
            snippet = "…" + snippet
        if start + width < len(text):
            snippet = snippet + "…"
        return snippet

    def _apply_facility_filter(self, scores: np.ndarray, facility_id: str | None) -> np.ndarray:
        adjusted = scores.copy()
        if not facility_id:
            return adjusted
        for idx, doc in enumerate(self.docs):
            doc_facility = doc.get("facility_id")
            if doc_facility == facility_id:
                adjusted[idx] += 0.08
            elif doc_facility is not None:
                # Context filtering: down-rank other facilities, keep network-wide docs.
                adjusted[idx] *= 0.55
        return adjusted

    def _rank(
        self,
        scores: np.ndarray,
        query_tokens: list[str],
        *,
        facility_id: str | None,
        top_k: int,
        min_score: float,
        backend: RetrievalBackend,
    ) -> list[RetrievedDoc]:
        scores = self._apply_facility_filter(scores, facility_id)
        ranked: list[RetrievedDoc] = []
        for idx, score in enumerate(scores.tolist()):
            if score < min_score:
                continue
            doc = self.docs[idx]
            ranked.append(
                RetrievedDoc(
                    doc=doc,
                    score=round(float(score), 4),
                    snippet=self._snippet(doc.get("text", ""), query_tokens),
                    backend=backend,
                )
            )
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked[:top_k]

    def search(
        self,
        query: str,
        *,
        facility_id: str | None = None,
        top_k: int = 3,
        min_score: float = 0.05,
    ) -> list[RetrievedDoc]:
        query_tokens = tokenize(query)
        if not query_tokens or not self.docs:
            return []

        # 1) Dense embedding vector search
        backend: RetrievalBackend = self.backend
        if self.backend == "openai_embeddings":
            try:
                query_vec = self._openai_embed_query(query)
            except Exception:
                query_vec = _hash_embed(query_tokens, self.embedding_dim)
                backend = "hash_embeddings"
        else:
            query_vec = _hash_embed(query_tokens, self.embedding_matrix.shape[1])

        embedding_scores = self.embedding_matrix @ query_vec
        hits = self._rank(
            embedding_scores,
            query_tokens,
            facility_id=facility_id,
            top_k=top_k,
            min_score=min_score,
            backend=backend,
        )
        if hits:
            return hits

        # 2) Reliability fallback: TF-IDF retrieval if embeddings produce no usable hits
        if self.tfidf_matrix.size == 0:
            return []
        tfidf_scores = self.tfidf_matrix @ self._tfidf(query_tokens)
        return self._rank(
            tfidf_scores,
            query_tokens,
            facility_id=facility_id,
            top_k=top_k,
            min_score=min_score,
            backend="tfidf_fallback",
        )


@lru_cache
def get_retriever() -> PolicyRetriever:
    return PolicyRetriever(load_policy_docs())
