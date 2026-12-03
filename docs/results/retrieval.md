# Retrieval results

Offline comparison of four ways to search the bank's 698 policy documents. Whole documents (title and content) are the unit; the median document is 928 characters, the longest 7,814.

Reproduce with `python -m bankagent.retrieval.evaluate`.

## Retrievers

| Name | How it works |
|---|---|
| BM25 | SQLite FTS5 with Porter stemming and its built-in BM25 ranking. The query's words are joined with OR, since FTS5's default AND almost never matches a long query. |
| Dense | `BAAI/bge-small-en-v1.5` embeddings (384 dimensions, 512-token input, with the model's recommended query prefix) and cosine similarity. Documents longer than 512 tokens are cut. |
| Hybrid | Reciprocal rank fusion of BM25 and dense, 100 candidates each, k = 60 (Cormack et al., 2009). |
| Hybrid + rerank | Hybrid's top 50 re-scored by the cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2` (512 tokens for query and document together). |

## Queries

Each scenario's customer instructions are used as one query, scored against the scenario's required documents (median 10). This uses the benchmark's own relevance labels. It is a demanding proxy: the instructions are long, include background the customer would never say, and one query stands in for a whole conversation's searches. Absolute numbers are therefore low; the comparison between retrievers is the point.

## Results

97 queries, all on CPU.

| Retriever | Recall@5 | Recall@10 | Recall@20 | Recall@50 | nDCG@10 | Median latency |
|---|---|---|---|---|---|---|
| BM25 | 0.122 | 0.195 | 0.239 | 0.442 | 0.207 | 30 ms |
| Dense | 0.159 | 0.254 | 0.374 | **0.585** | 0.276 | 149 ms |
| Hybrid | **0.190** | **0.265** | **0.376** | 0.570 | **0.288** | 180 ms |
| Hybrid + rerank | 0.102 | 0.184 | 0.311 | 0.570 | 0.189 | 3,910 ms |

Recall@k: share of a scenario's required documents found in the top k, averaged over scenarios. nDCG@10: like Recall@10, but hits nearer the top count more.

Paired differences (same 97 queries; mean difference with 95% bootstrap interval):

| Comparison | Recall@10 | nDCG@10 |
|---|---|---|
| Dense − BM25 | +0.059 [+0.008, +0.104] | +0.069 [+0.011, +0.121] |
| Hybrid − Dense | +0.012 [−0.027, +0.056] | +0.013 [−0.024, +0.054] |
| Hybrid + rerank − Hybrid | −0.082 [−0.132, −0.037] | −0.100 [−0.145, −0.057] |

## Findings

- **Dense search beats BM25**, by a small but clear margin.
- **Hybrid and dense can't be told apart** on these queries, in line with the τ-Knowledge paper's finding that the choice of retriever mattered little for agent success.
- **Reranking hurts here, and is about 20× slower.** The likely cause, not yet tested: the cross-encoder was trained on short web questions and reads query and document within one 512-token window, so with a whole scenario as the query most of each document is cut off. The agent's own searches will be short questions, which is the fair test.
- **Exact identifiers.** Searching for each of the 46 hidden-tool names that appear in the documents, a document naming the tool is in the top 5 for 46/46 names with BM25 and 44/46 with dense search.
- **No single search finds most of what a scenario needs:** about a quarter of the required documents in the top 10, even for the best retriever. The agent has to search several times with focused queries, which is why end-to-end agent runs, not this table, give the final word on retrieval.

**Current choice:** hybrid search, without reranking.
