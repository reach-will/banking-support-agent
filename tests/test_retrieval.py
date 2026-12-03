"""Retrieval: metrics, fusion and keyword search. No model downloads needed."""

from __future__ import annotations

import math

import pytest

from bankagent.retrieval import Hit
from bankagent.retrieval.bm25 import BM25Retriever, to_fts_query
from bankagent.retrieval.corpus import load_documents
from bankagent.retrieval.hybrid import rrf
from bankagent.retrieval.metrics import (
    bootstrap_ci,
    ndcg_at_k,
    paired_bootstrap_ci,
    recall_at_k,
)


def test_recall_at_k():
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 1) == 0.5
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 3) == 1.0


def test_ndcg_at_k():
    assert ndcg_at_k(["a", "b"], {"a", "b"}, 10) == 1.0
    assert ndcg_at_k(["x", "y"], {"a"}, 10) == 0.0
    # One relevant document at rank 2 out of one relevant: 1/log2(3).
    assert math.isclose(ndcg_at_k(["x", "a"], {"a"}, 10), 1 / math.log2(3))


def test_bootstrap_intervals():
    lo, hi = bootstrap_ci([0.5] * 20)
    assert lo == hi == 0.5
    mean, lo, hi = paired_bootstrap_ci([1.0, 1.0, 1.0], [0.0, 0.0, 0.0])
    assert (mean, lo, hi) == (1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        paired_bootstrap_ci([1.0], [1.0, 2.0])


def test_rrf_rewards_agreement():
    fused = rrf([[Hit("a", 9), Hit("b", 8)], [Hit("b", 0.9), Hit("c", 0.8)]])
    assert [h.doc_id for h in fused] == ["b", "a", "c"]
    assert math.isclose(fused[0].score, 1 / 62 + 1 / 61)


def test_fts_query_is_safe_or_query():
    assert to_fts_query('Card "lost" AND NEAR(x) card') == '"card" OR "lost" OR "and" OR "near" OR "x"'
    assert to_fts_query("?!") == ""


@pytest.fixture(scope="module")
def bm25():
    return BM25Retriever(load_documents())


def test_bm25_finds_document_by_its_title(bm25):
    doc = load_documents()[0]
    assert doc.id in [h.doc_id for h in bm25.search(doc.title, k=5)]


def test_bm25_ranks_best_first(bm25):
    hits = bm25.search("dispute a credit card transaction", k=10)
    assert len(hits) == 10
    assert all(a.score >= b.score for a, b in zip(hits, hits[1:]))
