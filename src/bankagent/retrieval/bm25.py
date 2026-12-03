"""Keyword search with SQLite FTS5 and its built-in BM25 ranking."""

from __future__ import annotations

import re
import sqlite3

from bankagent.retrieval import Hit
from bankagent.retrieval.corpus import Document

_WORD = re.compile(r"\w+", re.UNICODE)


def to_fts_query(text: str) -> str:
    """Free text to an FTS5 query: every word quoted (so FTS5 syntax in the text
    can't break the query) and joined with OR. FTS5's default is AND, which a
    long question would almost never satisfy; BM25 then ranks by matched terms."""
    words = dict.fromkeys(w.lower() for w in _WORD.findall(text))
    return " OR ".join(f'"{w}"' for w in words)


class BM25Retriever:
    name = "bm25"

    def __init__(self, docs: tuple[Document, ...]) -> None:
        self.conn = sqlite3.connect(":memory:")
        # Porter stemming on top of unicode61 tokens, so "disputes" matches "dispute".
        self.conn.execute(
            "CREATE VIRTUAL TABLE kb USING fts5("
            "doc_id UNINDEXED, title, content, tokenize = 'porter unicode61')"
        )
        self.conn.executemany(
            "INSERT INTO kb (doc_id, title, content) VALUES (?, ?, ?)",
            [(d.id, d.title, d.content) for d in docs],
        )

    def search(self, query: str, k: int = 10) -> list[Hit]:
        fts_query = to_fts_query(query)
        if not fts_query:
            return []
        # FTS5's bm25() is lower-is-better (negative); flip it so higher is better.
        rows = self.conn.execute(
            "SELECT doc_id, -bm25(kb) AS score FROM kb WHERE kb MATCH ? "
            "ORDER BY bm25(kb) LIMIT ?",
            (fts_query, k),
        ).fetchall()
        return [Hit(doc_id, score) for doc_id, score in rows]
