# Banking Support Agent (local)

[![tests](https://github.com/reach-will/banking-support-agent-local/actions/workflows/tests.yml/badge.svg)](https://github.com/reach-will/banking-support-agent-local/actions/workflows/tests.yml)

A customer-support agent for a simulated bank, built and evaluated entirely on one laptop: no paid APIs, no Docker. It searches a 698-document knowledge base and acts on customer accounts.

The data comes from the banking domain of [tau2-bench](https://github.com/sierra-research/tau2-bench) (MIT), copied unchanged. The bank's tool logic is ported from tau2 and credited, so it behaves exactly as the benchmark expects. Everything else is mine: storage, environment, agent loop, retrieval, simulated customer, grader, guardrails and traces. No tau2 package, harness or grader is used.

## What it is for

Practising and showing the parts of agent engineering a benchmark harness would otherwise do for me:

| Skill | In this project | Measured by |
|---|---|---|
| Tool calling | My own loop over a local model with the bank's tools | Rule-based function-call checks |
| Evaluation with ground truth | End-state grader against saved expected states | Task success, partial progress |
| Retrieval | BM25, dense, hybrid, reranker | Recall@k, nDCG@10, documents seen per task |
| Observability | OpenTelemetry traces in Phoenix | Latency and tokens per step; failures found from traces |
| Guardrails, human handoff | Checks in code, escalation tool | Policy adherence, escalation rate |

The hard part is a small local model. Evals have to show progress even when whole tasks fail.

## Running

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m pytest             # conformance test: all 97 tasks
```

For the model:

1. Install [Ollama](https://ollama.com) (on Windows: `winget install Ollama.Ollama`) and pull the models: `ollama pull qwen3:1.7b` and `ollama pull qwen3:4b`.
2. Start the project's own Ollama server, which uses the settings chosen in step 0 (flash attention, 8-bit KV cache) on port 11435 and leaves any machine-wide Ollama alone:
   ```bash
   python scripts/serve_ollama.py
   ```
3. Code talks to `OLLAMA_URL`, default `http://127.0.0.1:11435`.

## Docs

- [ADR 0001: new foundation, tau2 banking data only](docs/adr/0001-foundation-and-data.md)
- [ADR 0002: local, in-process stack](docs/adr/0002-local-in-process-stack.md)
- [ADR 0003: SQLite with one JSON record per row](docs/adr/0003-sqlite-json-records.md)
- [Tool contract: what must match tau2](docs/tool-contract.md)
- [Data](data/README.md)
- [Roadmap](docs/roadmap.md)
- [Step 0: what this machine can run](docs/measurements/step0-machine.md)

## Status

| Step | Status |
|---|---|
| Planning docs, data copied | done |
| 0. Measure the machine | done: [step0-machine.md](docs/measurements/step0-machine.md) |
| 1. Data and tools | done: all 97 tasks pass the conformance test |
| 2. Retrieval | not started |
| 3. Agent and grader | not started |
| 4. Traces | not started |
