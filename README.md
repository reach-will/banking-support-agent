# Banking Support Agent

[![tests](https://github.com/reach-will/banking-support-agent-local/actions/workflows/tests.yml/badge.svg)](https://github.com/reach-will/banking-support-agent-local/actions/workflows/tests.yml)

A customer-support agent for a retail bank. Customers ask about accounts, cards and disputes; the agent finds the relevant policy in the bank's knowledge base and carries out what the customer needs, such as filing a dispute, ordering a replacement card or logging an identity check, through the bank's account tools.

The bank, its policies and 97 customer scenarios come from the banking domain of the [τ²-bench](https://github.com/sierra-research/tau2-bench) agent benchmark ([how the two relate](#relationship-to-τ²-bench)). Each scenario has a known correct outcome, which is what makes the agent measurable.

## How it works

```
customer ──► agent loop ──► knowledge-base search ──► 698 policy documents
                 │            (BM25 + embeddings, fused with RRF)
                 │
                 └────────► account tools ──► bank database (SQLite)
                              many are hidden and must be discovered
                              in the knowledge base first
```

- **Knowledge-base search.** Hybrid retrieval: BM25 keyword search (SQLite FTS5) and dense vector search (sentence-transformers embeddings), combined with reciprocal rank fusion. Results: [docs/results/retrieval.md](docs/results/retrieval.md).
- **Account tools.** 68 tools that read and change customer records: 58 for the agent, 10 for the customer. 44 of the agent's tools are not offered up front: the policy documents name them, and the agent has to unlock one before using it, much as a new employee learns which internal system handles which case.
- **Bank database.** SQLite, one JSON record per row; each tool call runs in its own transaction.
- **Models.** The agent loop (in progress) talks to models through one interface, so local models (via Ollama) and hosted APIs are interchangeable.

## How it's evaluated

- **Did the customer get the right outcome?** For 87 scenarios, the bank's database after the conversation is compared row by row with the database the scenario's correct actions produce. 9 scenarios check the agent's actions instead (handing off to a human, using the right hidden tool), and 1 adds an LLM-judged statement.
- **Can that grade be trusted?** A conformance test replays every scenario's correct actions through this project's tools and checks they produce exactly the expected database, confirmed against τ²-bench's own state hashes. It runs in CI. Details: [docs/evaluation.md](docs/evaluation.md).
- **Does a change help?** Comparisons are paired (same scenarios before and after) and reported with bootstrap confidence intervals.

## Relationship to τ²-bench

[τ²-bench](https://github.com/sierra-research/tau2-bench) is an open benchmark from Sierra Research for conversational agents that use tools. In each scenario a language model plays the customer, the agent under test talks to it and calls tools, and the scenario is graded on the outcome, mainly the state of the database at the end. Its `banking_knowledge` domain adds a bank with a policy knowledge base that the agent has to search to know what to do.

This project builds its own agent and evaluation harness on top of that domain's data. It does not install or import τ²-bench.

| | Where it comes from |
|---|---|
| Policy documents, starting database, 97 scenarios | τ²-bench, copied unchanged ([data/README.md](data/README.md)) |
| Account tools' business logic | τ²-bench, ported file by file with credit ([`tau2_port/`](src/bankagent/tau2_port/)) |
| Expected end state of each scenario | Generated once by running the scenario's correct calls through τ²-bench itself |
| Storage, tool runtime, knowledge-base search, retrieval eval, conformance test | This project |
| Agent loop, model interface, simulated customer, scoring | This project (in progress) |

Scores use the same scenarios and the same database-based grading as τ²-bench, so they are measured in the same terms. They are not official τ²-bench results: the agent's prompts, the simulated customer and the search setup are this project's own, and the conformance test is what shows the tools and grading match.

## Status

- [x] Bank database, account tools and conformance test (all 97 scenarios pass)
- [x] Knowledge-base search: BM25, dense, hybrid and reranked, with an offline retrieval eval
- [ ] Agent loop and model interface
- [ ] Simulated customer and end-to-end scoring
- [ ] Tracing (OpenTelemetry)
- [ ] Guardrails and human handoff

## Getting started

Requires Python 3.12+.

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"        # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m pytest               # conformance and retrieval tests
```

Retrieval eval (dense search needs the `retrieval` extra; CPU PyTorch is enough):

```bash
.venv/Scripts/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/Scripts/pip install -e ".[retrieval]"
.venv/Scripts/python -m bankagent.retrieval.evaluate
```

## Project layout

```
src/bankagent/
  store.py          SQLite storage, one transaction per tool call
  environment.py    runs a tool call for the agent or the customer
  data.py           scenarios, start states, expected end states
  retrieval/        BM25, dense, hybrid, reranking, retrieval eval
  tau2_port/        the bank's tool logic, ported from τ²-bench
tests/              conformance and retrieval tests
data/               the bank's data and expected end states (see data/README.md)
docs/               evaluation, results, design decisions
```

## Design decisions

- [0001: Data and tools from τ²-bench](docs/adr/0001-foundation-and-data.md)
- [0002: Model-agnostic stack](docs/adr/0002-model-agnostic-stack.md)
- [0003: SQLite with one JSON record per row](docs/adr/0003-sqlite-json-records.md)

## Credits

The bank's data, scenarios and tool logic come from [τ²-bench](https://github.com/sierra-research/tau2-bench) by Sierra Research (MIT licence). The tool logic is ported in `src/bankagent/tau2_port/`, each file naming its source; [data/README.md](data/README.md) covers the data.
