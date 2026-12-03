"""Offline retrieval eval: one command, every retriever, one table.

Query set "task scenarios": each task's customer instructions (``user_scenario``)
as one query, scored against the task's ``required_documents``. A coarse check:
the instructions include things the customer would never say, and one query
stands for a whole conversation's worth of searches. It uses the benchmark's own
labels, so no hand labelling biases it.

Usage:  python -m bankagent.retrieval.evaluate [--no-models]
        --no-models: BM25 only (no model downloads).
Writes runs/retrieval-<timestamp>.json with per-query results.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import datetime

from bankagent.data import ROOT, load_task, task_ids
from bankagent.retrieval import Retriever
from bankagent.retrieval.bm25 import BM25Retriever
from bankagent.retrieval.corpus import load_documents
from bankagent.retrieval.metrics import bootstrap_ci, ndcg_at_k, paired_bootstrap_ci, recall_at_k

KS = (5, 10, 20, 50)


def task_scenario_queries() -> list[tuple[str, str, set[str]]]:
    queries = []
    for task_id in task_ids():
        task = load_task(task_id)
        queries.append(
            (task_id, task["user_scenario"]["instructions"], set(task["required_documents"]))
        )
    return queries


def build_retrievers(with_models: bool) -> list[Retriever]:
    docs = load_documents()
    bm25 = BM25Retriever(docs)
    if not with_models:
        return [bm25]
    from bankagent.retrieval.dense import DenseRetriever
    from bankagent.retrieval.hybrid import HybridRetriever, RerankedRetriever

    dense = DenseRetriever(docs)
    hybrid = HybridRetriever([bm25, dense])
    return [bm25, dense, hybrid, RerankedRetriever(hybrid, docs)]


def evaluate(retriever: Retriever, queries: list[tuple[str, str, set[str]]]) -> dict:
    rows = []
    for qid, text, relevant in queries:
        start = time.perf_counter()
        ranked = [h.doc_id for h in retriever.search(text, max(KS))]
        ms = (time.perf_counter() - start) * 1000
        row = {"query": qid, "n_relevant": len(relevant), "ms": round(ms, 1), "top10": ranked[:10]}
        row.update({f"recall@{k}": recall_at_k(ranked, relevant, k) for k in KS})
        row["ndcg@10"] = ndcg_at_k(ranked, relevant, 10)
        rows.append(row)
    summary = {m: statistics.mean(r[m] for r in rows) for m in [f"recall@{k}" for k in KS] + ["ndcg@10"]}
    summary["recall@10_ci"] = bootstrap_ci([r["recall@10"] for r in rows])
    summary["ndcg@10_ci"] = bootstrap_ci([r["ndcg@10"] for r in rows])
    summary["median_ms"] = statistics.median(r["ms"] for r in rows)
    return {"retriever": retriever.name, "summary": summary, "rows": rows}


def main(argv: list[str]) -> None:
    queries = task_scenario_queries()
    results = [evaluate(r, queries) for r in build_retrievers("--no-models" not in argv)]

    header = f"{'retriever':<34}" + "".join(f"{'R@' + str(k):>7}" for k in KS) + f"{'nDCG@10':>9}{'ms':>8}"
    print(f"Query set: task scenarios ({len(queries)} queries, required_documents as labels)\n")
    print(header)
    print("-" * len(header))
    for res in results:
        s = res["summary"]
        print(
            f"{res['retriever']:<34}"
            + "".join(f"{s[f'recall@{k}']:>7.3f}" for k in KS)
            + f"{s['ndcg@10']:>9.3f}{s['median_ms']:>8.1f}"
        )
    print("\n95% bootstrap intervals (over queries):")
    for res in results:
        s = res["summary"]
        lo, hi = s["recall@10_ci"]
        nlo, nhi = s["ndcg@10_ci"]
        print(f"  {res['retriever']:<34} R@10 [{lo:.3f}, {hi:.3f}]   nDCG@10 [{nlo:.3f}, {nhi:.3f}]")

    if len(results) > 1:
        print("\nPaired differences, each retriever minus the one above it (95% bootstrap):")
        for prev, cur in zip(results, results[1:]):
            parts = []
            for metric in ("recall@10", "ndcg@10"):
                mean, lo, hi = paired_bootstrap_ci(
                    [r[metric] for r in cur["rows"]], [r[metric] for r in prev["rows"]]
                )
                parts.append(f"{metric} {mean:+.3f} [{lo:+.3f}, {hi:+.3f}]")
            print(f"  {cur['retriever']:<34} " + "   ".join(parts))

    out = ROOT / "runs" / f"retrieval-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"query_set": "task_scenarios", "results": results}, indent=1), encoding="utf-8")
    print(f"\nwrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
