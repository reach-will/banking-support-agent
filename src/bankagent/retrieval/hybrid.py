"""Hybrid search with reciprocal rank fusion, and cross-encoder reranking."""

from __future__ import annotations

from bankagent.retrieval import Hit, Retriever
from bankagent.retrieval.corpus import Document

# k = 60 is the constant from the RRF paper (Cormack, Clarke and Buettcher, SIGIR 2009).
RRF_K = 60


def rrf(rankings: list[list[Hit]], k: int = RRF_K) -> list[Hit]:
    """Fuse rankings by rank, not score: score(d) = sum over lists of 1 / (k + rank)."""
    fused: dict[str, float] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            fused[hit.doc_id] = fused.get(hit.doc_id, 0.0) + 1.0 / (k + rank)
    return [Hit(d, s) for d, s in sorted(fused.items(), key=lambda x: -x[1])]


class HybridRetriever:
    """Each retriever returns ``depth`` candidates; RRF fuses them."""

    def __init__(self, retrievers: list[Retriever], depth: int = 100) -> None:
        self.retrievers = retrievers
        self.depth = depth
        self.name = "hybrid (" + " + ".join(r.name.split(" ")[0] for r in retrievers) + ", RRF)"

    def search(self, query: str, k: int = 10) -> list[Hit]:
        return rrf([r.search(query, self.depth) for r in self.retrievers])[:k]


# cross-encoder/ms-marco-MiniLM-L-6-v2: 22M parameters, trained on MS MARCO
# question-passage pairs; reads query and document together, 512-token limit.
DEFAULT_RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class RerankedRetriever:
    """A first-stage retriever's top ``candidates``, re-scored by a cross-encoder."""

    def __init__(
        self,
        first_stage: Retriever,
        docs: tuple[Document, ...],
        model_name: str = DEFAULT_RERANKER,
        candidates: int = 50,
    ) -> None:
        from sentence_transformers import CrossEncoder

        self.first_stage = first_stage
        self.text = {d.id: d.text for d in docs}
        self.model = CrossEncoder(model_name, device="cpu")
        self.candidates = candidates
        self.name = f"{first_stage.name} + rerank"

    def search(self, query: str, k: int = 10) -> list[Hit]:
        pool = self.first_stage.search(query, self.candidates)
        if not pool:
            return []
        scores = self.model.predict([(query, self.text[h.doc_id]) for h in pool])
        ranked = sorted(zip(pool, scores), key=lambda x: -float(x[1]))
        return [Hit(h.doc_id, float(s)) for h, s in ranked[:k]]
