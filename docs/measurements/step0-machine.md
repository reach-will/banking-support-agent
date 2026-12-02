# Step 0: what this machine can run

- Date: 2026-12-02
- Machine: NVIDIA RTX 2050 (4 GB), 16 GB RAM, i5-12450H, Windows 11
- Ollama 0.40.19 (winget), models `qwen3:1.7b` (1.4 GB, Q4_K_M) and `qwen3:4b` (2.5 GB, Q4_K_M)
- Script: `scripts/measure_models.py`; raw results: `runs/step0-20261202-095751.json` (not committed)

## A. Speed and memory by context size

Prompt: real knowledge-base documents filling about 70% of the window; 128 tokens generated (the 1.7B model stopped earlier). `GPU share` is the part of the model Ollama placed in video memory (`/api/ps`); the rest runs on the CPU.

| Model | Context | Prompt tokens | Reading (tok/s) | Writing (tok/s) | GPU share |
|---|---|---|---|---|---|
| qwen3:1.7b | 8,192 | 4,458 | 2,791 | **51.8** | 100% |
| qwen3:1.7b | 16,384 | 8,572 | 1,819 | 16.7 | 70% |
| qwen3:1.7b | 32,768 | 17,471 | 1,454 | 4.3 | 43% |
| qwen3:4b | 4,096 | 2,154 | 135 | 17.0 | 66% |
| qwen3:4b | 8,192 | 4,452 | 982 | 8.0 | 55% |
| qwen3:4b | 16,384 | 8,566 | 585 | 3.1 | 44% |
| qwen3:4b | 32,768 | 17,465 | 581 | 1.2 | 29% |

The 1.7B row at 4,096 is left out: it was the first call after install (60 s model load, 3.2 tok/s) and doesn't represent steady state.

**Reading:** writing speed falls as soon as the model no longer fits in video memory, and the context window's memory (KV cache) is what pushes it out. The 4B model never fits fully, even at 4,096.

## B. Tool calls

Five of tau2's agent tools with tau2's names, arguments and transfer-reason list; six single-step cases (look up by name, look up by ID, log verification after the customer confirms two fields, change email after verification, transfer for a deceased account holder, a goodbye that needs no tool); 3 repeats each; context 8,192.

| Model | Thinking | Right call (or rightly none) | Schema-valid calls | Median time per turn |
|---|---|---|---|---|
| qwen3:1.7b | off | 16/18 | 18/18 | 2.7 s |
| qwen3:1.7b | on | 17/18 | 18/18 | 4.8 s |
| qwen3:4b | off* | 13/18 | 18/18 | 27.5 s |
| qwen3:4b | on | **18/18** | 18/18 | 26.2 s |

- **Every call that was made passed IBM's rule-based checks** (right tool name, required arguments present, string types, no invented arguments, transfer reason from the list). On these easy cases, the failures were never malformed calls; they were **not calling**.
- **1.7B failures (3):** answered in words instead of calling ("Let me check that for you." with no call), or asked for information it didn't need.
- **\*The 4B "thinking off" rows are not valid.** `qwen3:4b` currently is a thinking-only model (Ollama reports a 262,144-token context and thinking on by default; it matches Qwen3-4B-Thinking-2507). With thinking "off", its reasoning went into the reply text, hit the 512-token limit and never reached the call. Treat the 4B as thinking-only.

## What this decides

- **Agent model for the prototype: `qwen3:1.7b`**, kept at or under 8,192 tokens of context so it stays fully on the GPU (about 50 tok/s, a few seconds per turn). That makes a context budget a design rule: system prompt, tool schemas, retrieved documents and conversation must fit in 8k, so retrieval returns few documents and old turns get summarised or dropped.
- **`qwen3:4b` (thinking) as the comparison model:** perfect on these cases but about 10× slower per turn (~25 s at 8k). Usable for small runs, not for many repeats.
- **Throughput, rough:** a task with ~20 agent turns takes ~1–2 minutes on 1.7B and ~10 minutes on 4B, before the simulated customer's own turns. Not yet measured on real tasks.

## Limits of this measurement

- Six easy single-step cases, 3 repeats: enough to pick models and settings, not to predict task success.
- Real tasks need many steps, policy from documents, and 14+ tools at once.

## Follow-up: flash attention and a quantized KV cache

Same speed test, each setting on a separate Ollama server (port 11435) so the installed app's settings stay untouched (`scripts/kv_cache_experiment.sh`; server logs confirm `--flash-attn on --cache-type-k/v <type>`). Writing speed in tok/s, GPU share in brackets. Raw results: `runs/step0-fa-*.json`, `runs/step0-fa-q8-*.json`, `runs/step0-fa-q4-*.json`.

| Model | Context | Default | Flash attention | + 8-bit cache (q8_0) | + 4-bit cache (q4_0) |
|---|---|---|---|---|---|
| qwen3:1.7b | 8,192 | 51.8 (100%) | 52.2 (100%) | 57.9 (100%) | 60.5 (100%) |
| qwen3:1.7b | 16,384 | 16.7 (70%) | 16.2 (70%) | **50.8 (100%)** | 50.4 (100%) |
| qwen3:1.7b | 32,768 | 4.3 (43%) | 4.7 (43%) | 13.8 (63%) | **32.8 (86%)** |
| qwen3:4b | 8,192 | 8.0 (55%) | 7.5 (55%) | 17.4 (66%) | **21.0 (73%)** |
| qwen3:4b | 16,384 | 3.1 (44%) | 3.7 (44%) | 11.2 (54%) | **15.4 (64%)** |
| qwen3:4b | 32,768 | 1.2 (29%) | 1.4 (29%) | 6.4 (41%) | 8.5 (53%) |

The first 1.7B call at 4,096 in each run is a warm-up outlier (6–9 tok/s) and is left out.

- Flash attention alone changes nothing here; the gain comes from the smaller cache.
- **8-bit cache doubles the 1.7B model's usable context: 16k stays fully on the GPU at ~50 tok/s.** It also doubles to triples the 4B's speed.
- 4-bit cache goes further (1.7B at 32k: 33 tok/s), but a 4-bit cache is the setting more likely to cost answer quality. Not measured here: the tool-call test was not rerun under these settings.

**Tool-call test rerun under flash attention + 8-bit cache, at 16,384 context** (`runs/step0-q8-tools16k-*.json`):

| Model | Thinking | Right call (or rightly none) | Schema-valid | Median time per turn |
|---|---|---|---|---|
| qwen3:1.7b | off | 17/18 (was 16/18) | 18/18 | 0.5 s |
| qwen3:1.7b | on | 18/18 (was 17/18) | 18/18 | 2.5 s |
| qwen3:4b | on | 18/18 (was 18/18) | 18/18 | 22.4 s |

No sign of lost quality on these cases (same seeds, so the runs are close to paired; differences of one case are noise at this size). The 4B "off" rows are again invalid (thinking-only model).

**Decision:** the project runs its own Ollama server with flash attention + 8-bit cache (`scripts/serve_ollama.py`, port 11435), and the 1.7B context budget is **16k**. The 4-bit cache stays in reserve, to be tried only if 16k is too small, and then measured for quality, not just speed.

## Worth trying next

- A non-thinking 4B instruct variant, if Ollama offers one, for a fair speed comparison.
