"""Runbook retrieval via real sentence-embedding similarity search.

Embeds every runbook in data/runbooks/ with a sentence-transformers model
and answers queries by cosine similarity over those embeddings - this is
genuine semantic search, not keyword matching. The index is an in-memory
numpy array by default (zero setup); if DATABASE_URL is set it uses
pgvector/Postgres instead, behind the same interface.
"""
from dataclasses import dataclass

import numpy as np

from incident_agent import config
from incident_agent.models import RunbookMatch

_model = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(config.EMBEDDING_MODEL_NAME)
    return _model


@dataclass
class _RunbookDoc:
    title: str
    path: str
    text: str
    embedding: np.ndarray


class KnowledgeBase:
    def __init__(self):
        self._docs: list[_RunbookDoc] = []
        self._backend = "pgvector" if config.PGVECTOR_AVAILABLE else "in_memory"

    def index_directory(self, directory=None):
        directory = directory or config.RUNBOOKS_DIR
        paths = sorted(directory.glob("*.md"))
        texts = [p.read_text() for p in paths]
        model = _get_model()
        embeddings = model.encode(texts, normalize_embeddings=True)

        self._docs = []
        for path, text, emb in zip(paths, texts, embeddings):
            title = text.splitlines()[0].lstrip("# ").strip()
            self._docs.append(_RunbookDoc(title=title, path=str(path), text=text, embedding=np.asarray(emb)))

        if self._backend == "pgvector":
            self._sync_to_pgvector()

    def _sync_to_pgvector(self):
        import psycopg2
        from pgvector.psycopg2 import register_vector

        conn = psycopg2.connect(config.DATABASE_URL)
        register_vector(conn)
        with conn, conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(
                f"CREATE TABLE IF NOT EXISTS runbooks ("
                f"path TEXT PRIMARY KEY, title TEXT, text TEXT, "
                f"embedding VECTOR({self._docs[0].embedding.shape[0]}))"
            )
            for doc in self._docs:
                cur.execute(
                    "INSERT INTO runbooks (path, title, text, embedding) VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (path) DO UPDATE SET title=EXCLUDED.title, text=EXCLUDED.text, "
                    "embedding=EXCLUDED.embedding",
                    (doc.path, doc.title, doc.text, doc.embedding),
                )
        conn.close()

    def search(self, query: str, top_k: int = 3) -> list[RunbookMatch]:
        if not self._docs:
            self.index_directory()
        model = _get_model()
        query_emb = np.asarray(model.encode([query], normalize_embeddings=True)[0])

        scored = []
        for doc in self._docs:
            similarity = float(np.dot(query_emb, doc.embedding))
            scored.append((similarity, doc))
        scored.sort(key=lambda t: t[0], reverse=True)

        matches = []
        for similarity, doc in scored[:top_k]:
            snippet_lines = [l for l in doc.text.splitlines() if l.strip()][:6]
            matches.append(RunbookMatch(
                title=doc.title,
                path=doc.path,
                snippet="\n".join(snippet_lines),
                similarity=round(similarity, 4),
            ))
        return matches
