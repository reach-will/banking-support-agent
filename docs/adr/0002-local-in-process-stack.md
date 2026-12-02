# ADR 0002: Local, in-process stack for the first prototype

- Status: accepted
- Date: 2026-12-02

## Context

- No paid APIs.
- No Docker for the first prototype: everything installs on the machine and runs in-process or as one local program.
- The machine (checked 2026-12-02): NVIDIA RTX 2050 with 4 GB of video memory, 16 GB RAM, Intel i5-12450H, about 21 GB free disk, Windows 11.
- 4 GB of video memory fits models of about 3–4B parameters; larger ones spill into RAM and slow down. Expect low whole-task success on τ-banking (frontier models reach roughly 25–55%). Not yet measured.

## Decision

| Need | Choice | Why |
|---|---|---|
| LLM (agent, simulated customer) | **Ollama**, native Windows install; small Qwen3 models to start, sizes picked by measurement (roadmap step 0) | Local, supports tool calling |
| Database and documents | **SQLite** (Python standard library), in memory or one file | No server. FTS5 gives full-text search with a built-in BM25 rank. |
| Dense search | **sentence-transformers** embeddings + numpy | 698 short documents fit in memory; a matrix product is enough |
| Reranker | sentence-transformers cross-encoder | Local; CPU is fine |
| Traces | **OpenTelemetry SDK** → **Arize Phoenix** (`pip install arize-phoenix`, `phoenix serve`, UI on `localhost:6006`) | A trace viewer without Docker. OpenTelemetry keeps the code independent of the viewer. |
| Evals | My own Python, run with pytest | The evals are the project's evidence |

**Not now:**
- **Langfuse self-hosted.** v3 needs a web server, worker, Postgres, ClickHouse, Redis and S3-compatible storage; its scaling docs list minimums adding up to about 25 GB of RAM. Revisit with Docker or a bigger machine. Because traces go through OpenTelemetry, switching later is a change of exporter.
- **Postgres + pgvector.** Needs a server (and pgvector on Windows needs building). SQLite covers the prototype; Postgres comes with the Docker step.
- **Agent frameworks (LangChain, LangGraph).** They would hide the loop and the retrieval I'm here to build.

## Consequences

- One `pip install` plus Ollama gets the whole prototype running.
- Model quality, not the stack, is the main limit. Evals must still show progress when whole tasks fail (partial-progress metrics, roadmap step 3).
- Moving to Postgres, Langfuse and Docker later is a planned step, not a rewrite: storage sits behind my own data-access code, and traces behind OpenTelemetry.

## Sources

- Phoenix, run from the terminal: https://arize.com/docs/phoenix/self-hosting/deployment-options/terminal
- Langfuse self-hosting and scaling: https://langfuse.com/self-hosting, https://langfuse.com/self-hosting/configuration/scaling
