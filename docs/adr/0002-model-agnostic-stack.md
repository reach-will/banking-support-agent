# 0002: Model-agnostic stack

- Status: accepted
- Date: 2026-12-02

## Context

The agent and the simulated customer need language models with tool calling; retrieval needs an embedding model. Which models are worth using changes quickly, and comparing them (quality against latency and cost) is part of evaluating the agent. Development should also be possible without per-call costs.

## Decision

| Need | Choice |
|---|---|
| Language models | One small interface (`chat(messages, tools) -> reply + tool calls`) with interchangeable backends. First backend: Ollama, serving open models such as Qwen3 locally. Hosted APIs are added as further backends. |
| Database | SQLite ([0003](0003-sqlite-json-records.md)) |
| Keyword search | SQLite FTS5 (BM25) |
| Vector search | sentence-transformers embeddings, cosine similarity in numpy; at 698 documents an exhaustive search takes milliseconds |
| Tracing | OpenTelemetry, so any compatible backend can show the traces |
| Evals | This project's own metrics and tests (pytest) |

No agent framework: the agent loop, retrieval and evaluation are the core of the project and are kept explicit.

Each run records which models it used, so results from different backends are never mixed in one table.

## Consequences

- Swapping a model is a configuration change, and model comparisons run on the same scenarios.
- Everything runs on one machine with no services to operate. Moving to Postgres with pgvector, or to a hosted tracing backend, is a contained change: storage sits behind `store.py` and traces behind OpenTelemetry.
- Small local models are weaker than hosted ones; scores are always reported with the model that produced them.

## Alternatives considered

- **One hosted API from the start:** simplest code, but ties every result to one vendor and makes development costly.
- **LangChain or LangGraph:** faster to start, but hides the loop and retrieval behaviour that the evaluation needs to see.
- **Postgres with pgvector from day one:** the eventual production shape, but a server to run before anything else works; deferred until scale or concurrency needs it.
