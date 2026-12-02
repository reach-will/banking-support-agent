# Roadmap

Prototype first: small, complete, every part measured. Each step's eval is written before tuning.

## 0. Measure the machine

- Install Ollama. Time two or three small models (e.g. Qwen3 1.7B and 4B): tokens per second, the largest context that fits in memory, and whether tool calls come out valid on a few banking tools.
- **Done when:** a short note with measured numbers picks the models and says how many task runs per hour are realistic.

## 1. Data and tools

- Load `db.json` plus each task's starting data into SQLite.
- Write the tools with tau2's names and arguments ([tool-contract.md](tool-contract.md)).
- Conformance test: every task's correct calls, run through my tools, reach `data/expected_states/`, row by row.
- **Done when:** all tasks pass conformance, or each failure is explained in a committed note.
- **Done 2026-12-02:** tools ported from tau2 ([ADR 0001 amendment](adr/0001-foundation-and-data.md)) onto SQLite JSON records ([ADR 0003](adr/0003-sqlite-json-records.md)); all 97 tasks pass ([tool-contract.md](tool-contract.md)).

## 2. Retrieval

- BM25 (SQLite FTS5), dense (sentence-transformers), hybrid (reciprocal rank fusion), hybrid + reranker. Whole documents as the unit.
- About 20 questions of my own, labelled with document IDs; plus each task's scenario as a query, scored against `required_documents`.
- **Done when:** one command prints Recall@k and nDCG@10 for every retriever.

## 3. Agent and grader

- My own agent loop over Ollama, with the tools and a `kb_search` tool.
- Grader: end state compared row by row with the expected state (`DB` tasks); tau2's call-matching rule (`ACTION` tasks).
- **Function-call checks, rule-based** (IBM's list): wrong tool name, missing required argument, wrong type, value outside allowed values, invented argument.
- **Partial progress**, because whole-task success may sit near 0: share of correct calls made, rows wrong at the end, share of required documents seen. Each kept only if it moves with task success.
- Start with 5 easy tasks and a scripted customer (fixed messages), so the agent is tested before the simulated customer adds noise.
- **Done when:** a table for the 5 tasks shows success, partial progress, function-call errors, tokens and latency per task.

## 4. Traces

- OpenTelemetry spans for IBM's four log types: user interaction, LLM call, tool call, agent decision. Viewed in Phoenix.
- **Done when:** one failure is found through its trace, fixed, and shown before and after.

## After the prototype

- Simulated customer (local model), checked by reading transcripts.
- Guardrails in code: identity verified before writes, step limits, schema checks. Policy-adherence rate.
- Human handoff and approval for risky writes; escalation rate.
- Prompt-injection test set; resistance rate.
- More tasks, then simpler tasks of my own for patterns the small models fail on.
- Two model sizes compared on success against latency and tokens.
- Docker, Postgres + pgvector, Langfuse.
