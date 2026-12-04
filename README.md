# Banking Support Agent

[![tests](https://github.com/reach-will/banking-support-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/reach-will/banking-support-agent/actions/workflows/tests.yml)

A customer-support agent for a retail bank. Customers ask about accounts, cards and disputes; the agent looks up the bank's internal policy, follows it, and carries out the request through the bank's account tools.

**Status: in progress.** The bank environment, grading, knowledge-base search and a first agent loop are built and tested. The agent runs on 5 scenarios with a scripted customer; the simulated customer is next.

## The task

The bank, Rho-Bank, comes from the banking domain of [τ²-bench](https://github.com/sierra-research/tau2-bench), Sierra Research's benchmark for customer-service agents. It has 698 internal policy documents, a database of customers, accounts, cards and transactions, and 97 scenarios. In each scenario a language model plays a customer with a script and a goal, and the scenario has one correct outcome.

One scenario, shortened:

> **Customer:** "My credit card balance seems higher than it should be. Can you show me my recent transactions?"
>
> She doesn't recognise two charges, from "Electronics Express Miami" and "GamerZone LA", and wants the card replaced, shipped to her work address rather than her home.

To get it right, the agent has to:

1. **Verify her identity** and log the check; the policy requires it before ordering.
2. **Find the right policy.** Searching the knowledge base leads to *How to Order a Replacement Credit Card (Internal)*: record one reason (`fraud_suspected`), confirm the shipping address, and for fraud strongly recommend expedited shipping.
3. **Unlock a hidden tool.** The same document names the tool to use, `order_replacement_credit_card_7291`. It isn't in the agent's tool list; the agent only learns it exists by reading the policy, and must unlock it before calling it.
4. **Act on the details:** order the replacement for her Silver card, reason `fraud_suspected`, shipped expedited to her work address.

The scenario is graded on the bank's database afterwards: it must contain exactly the expected identity check, replacement order and closed old card. Shipping to her home address, or skipping the expedited shipping she accepted, fails it.

## How it works

```
customer ──► agent loop ──► knowledge-base search ──► 698 policy documents
                 │            (BM25 + embeddings, fused with RRF)
                 │
                 └────────► account tools ──► bank database (SQLite)
                              many hidden until the policy names them
```

The agent works entirely through tool calling, and searching the knowledge base is one of its tools: it decides when to search and what to ask, as often as a case needs (agentic RAG), instead of getting one search's results up front.

- **Knowledge-base search.** Hybrid retrieval: BM25 keyword search (SQLite FTS5) and dense vector search (sentence-transformers embeddings), combined with reciprocal rank fusion. Compared against reranking and each method alone in [docs/results/retrieval.md](docs/results/retrieval.md).
- **Account tools.** 68 tools that read and change customer records: 58 for the agent, 10 for the customer (for example, reading the last four digits of their own card). 44 of the agent's tools are hidden until unlocked, as in the example.
- **Models.** The agent loop talks to models through one interface, so local models (via Ollama) and hosted APIs are interchangeable and can be compared on the same scenarios.

## How it's evaluated

- **Ground truth.** 87 scenarios are graded on the final database, compared row by row with the expected one. 9 are graded on the agent's actions (for example, handing off to a human with the right reason), and 1 adds an LLM-judged statement.
- **Trusting the grade.** A conformance test runs every scenario's correct actions through this project's tools and checks they produce exactly the expected database, confirmed against τ²-bench's own state hashes. It runs in CI; see [docs/evaluation.md](docs/evaluation.md).
- **Comparing changes.** Every comparison is paired (same scenarios before and after) and reported with bootstrap confidence intervals, as in the retrieval results.

## Built on τ²-bench

The policy documents, database and scenarios are copied from τ²-bench unchanged, and the account tools' business logic is ported from it, credited file by file in [`tau2_port/`](src/bankagent/tau2_port/) (MIT licence). Each scenario's expected end state was produced once by running its correct actions through τ²-bench itself. Everything else, from storage and search to the agent and its evaluation, is this project's own; τ²-bench is not installed or imported. Scores use the same scenarios and grading but are not official τ²-bench results, since the agent's prompts and the simulated customer are this project's. Details: [data/README.md](data/README.md) and [design decision 0001](docs/adr/0001-foundation-and-data.md).

## Status

- [x] Bank database, account tools and conformance test (all 97 scenarios pass)
- [x] Knowledge-base search: BM25, dense, hybrid and reranked, with an offline retrieval eval
- [x] Agent loop (ported from τ²-bench's agent) and model interface, with an Ollama backend
- [x] Grading plus a diagnostic checklist and rule-based tool-call checks; scripted customer for 5 scenarios
- [ ] Simulated customer and end-to-end scoring
- [ ] Tracing (OpenTelemetry)
- [x] Identity guardrail: no change to a customer's data until they have given 2 of their details ([0004](docs/adr/0004-identity-guardrail.md))
- [ ] Human handoff with the right reason

## Getting started

Requires Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                             # conformance and retrieval tests
```

To run the retrieval eval, install the `retrieval` extra. CPU PyTorch is enough, and much smaller:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[retrieval]"
python -m bankagent.retrieval.evaluate
```

To run the agent on the scripted scenarios, start the project's Ollama server (it runs `qwen3:1.7b` with settings for small GPUs) and run:

```bash
python scripts/serve_ollama.py &
python -m bankagent.run --scripted-all
```

## Project layout

```
src/bankagent/
  store.py          SQLite storage, one transaction per tool call
  environment.py    runs a tool call for the agent or the customer
  data.py           scenarios, start states, expected end states
  agent.py          the agent: prompt, tools, tool-calling loop, tool-call checks
  simulation.py     runs one conversation between a customer and the agent
  grading.py        pass/fail by the scenario's rules, plus the diagnostic checklist
  models/           one chat interface; Ollama backend
  run.py            runs scenarios and prints a results table
  retrieval/        BM25, dense, hybrid, reranking, retrieval eval
  tau2_port/        the bank's tool logic, ported from τ²-bench
tests/              conformance and retrieval tests
data/               the bank's data and expected end states
docs/               evaluation, results, design decisions
```

## Design decisions

- [0001: Data and tools from τ²-bench](docs/adr/0001-foundation-and-data.md)
- [0002: Model-agnostic stack](docs/adr/0002-model-agnostic-stack.md)
- [0003: SQLite with one JSON record per row](docs/adr/0003-sqlite-json-records.md)
- [0004: Identity checks enforced in code](docs/adr/0004-identity-guardrail.md)
