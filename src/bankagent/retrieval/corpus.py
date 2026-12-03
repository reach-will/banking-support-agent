"""The knowledge base: 698 documents copied from tau2 (id, title, content)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import cache

from bankagent.data import TAU2


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    content: str

    @property
    def text(self) -> str:
        """What gets indexed: title and content."""
        return f"{self.title}\n\n{self.content}"


@cache
def load_documents() -> tuple[Document, ...]:
    docs = []
    for path in sorted((TAU2 / "documents").glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        docs.append(Document(raw["id"], raw["title"], raw["content"]))
    return tuple(docs)


def corpus_fingerprint(docs: tuple[Document, ...]) -> str:
    """Changes whenever any document changes; used to key embedding caches."""
    h = hashlib.sha256()
    for d in docs:
        h.update(d.id.encode())
        h.update(d.text.encode())
    return h.hexdigest()[:16]
