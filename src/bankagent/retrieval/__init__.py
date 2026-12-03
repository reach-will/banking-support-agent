"""Search over the knowledge base: keyword (BM25), dense, hybrid (RRF), reranked.

Every retriever has the same shape: ``search(query, k) -> list[Hit]``, best first.
Whole documents are the unit (no chunking): median 928 characters, longest 7,814.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Hit:
    doc_id: str
    score: float


class Retriever(Protocol):
    name: str

    def search(self, query: str, k: int = 10) -> list[Hit]: ...
