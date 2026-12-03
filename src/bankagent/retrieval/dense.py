"""Dense search: sentence-transformers embeddings, cosine similarity with numpy.

698 short documents fit in memory as one matrix; a matrix-vector product per
query is all the vector search needed at this size (docs/adr/0002). Embeddings are cached on
disk per model and corpus version, so the index rebuilds in seconds.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from bankagent.data import ROOT
from bankagent.retrieval import Hit
from bankagent.retrieval.corpus import Document, corpus_fingerprint

CACHE = ROOT / ".cache" / "embeddings"

# BAAI/bge-small-en-v1.5: 33M parameters, 384 dimensions, 512-token input.
# Small enough for CPU; its model card recommends this prefix for search queries.
DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = {"BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: "}


class DenseRetriever:
    def __init__(self, docs: tuple[Document, ...], model_name: str = DEFAULT_MODEL) -> None:
        from sentence_transformers import SentenceTransformer

        self.name = f"dense ({model_name.split('/')[-1]})"
        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device="cpu")
        self.ids = [d.id for d in docs]
        self.matrix = self._embed_docs(docs)

    def _embed_docs(self, docs: tuple[Document, ...]) -> np.ndarray:
        path = CACHE / f"{self.model_name.replace('/', '__')}-{corpus_fingerprint(docs)}.npy"
        if path.exists():
            return np.load(path)
        matrix = self.model.encode(
            [d.text for d in docs], batch_size=32, normalize_embeddings=True, show_progress_bar=False
        ).astype(np.float32)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        np.save(path, matrix)
        return matrix

    def search(self, query: str, k: int = 10) -> list[Hit]:
        q = self.model.encode(
            QUERY_PREFIX.get(self.model_name, "") + query, normalize_embeddings=True
        ).astype(np.float32)
        scores = self.matrix @ q
        top = np.argsort(-scores)[:k]
        return [Hit(self.ids[i], float(scores[i])) for i in top]
