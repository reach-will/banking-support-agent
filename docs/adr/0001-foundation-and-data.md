# ADR 0001: New foundation, tau2 banking data only

- Status: accepted (amended 2026-12-02: the tool layer is a port, see "Amendment")
- Date: 2026-12-02

## Context

I want to learn and show the parts of agent engineering that a benchmark harness would otherwise do for me: the agent loop, tools, evaluation, observability, guardrails and human handoff. With tau2's harness, a custom agent only replaces the agent; the tools, simulated customer and grader stay tau2's.

Writing a realistic domain with ground truth myself would take weeks before any engineering starts. tau2's banking domain already has a policy knowledge base, a database and 97 tasks with correct outcomes.

tau2-bench splits into three layers (checked at `eb922f2`):

1. **Data** (`data/tau2/domains/banking_knowledge/`): database, documents, tasks, prompt templates.
2. **Domain code** (`src/tau2/domains/banking_knowledge/`): what each tool does to the database (`tools.py`), the schema (`data_model.py`), ID generators and the fixed clock (`utils.py`).
3. **Harness** (`src/tau2/`: `agent/`, `user/`, `evaluator/`, `orchestrator/`, `runner/`, `metrics/`).

A task stores its correct outcome as **tool calls**, not as a database. tau2's grader (`evaluator/evaluator_env.py`) replays those calls through layer 2 and compares database hashes. So the expected end state depends on layer 2.

## Decision

- **Copy layer 1** into `data/tau2_banking/`, unchanged.
- **Copy the expected end states** already generated with layer 2 (from the sibling project `banking-support-agent`) into `data/expected_states/`. After that, no tau2 code is used or installed.
- **Write everything else myself:** database loading, tools, agent, retrieval, simulated customer, grader, guardrails, traces.
- **Keep tau2's tool names and arguments** for every tool that writes, so the correct calls in the tasks run on my tools unchanged. My tools must reach the saved end states from those calls; a conformance test checks it (see [tool-contract.md](../tool-contract.md)).
- **No obligation to the benchmark.** Tasks too hard for the models I can run are set aside or complemented by simpler tasks of my own, reported as a separate set. No leaderboard runs.

## Consequences

- The tool layer is the one part I can't design freely, because the ground truth is written in its vocabulary. Everything around it is mine.
- Results are not comparable with the tau2 leaderboard, and are never presented as such.
- If I later want different tools, the correct calls must be translated and the translation proven by reaching the same end states.

## Amendment (2026-12-02): the tool layer is ported from tau2

The tools are about 4,700 lines of tau2's business logic (68 tools, 42 of which write), and the tasks' correct calls use the hidden-tool mechanism plus 42 different hidden tools. To reach the expected states, every rule must behave exactly like tau2's. Rewriting them would be days of work on bank rules, not on the skills this project is for.

- **Ported, credited under tau2's MIT licence** (`src/bankagent/tau2_port/`): the tools, their query helpers, the ID generators and fixed clock, and the decorators they use. Each file names its source file and commit and lists what changed (imports only, for the tools).
- **Mine:** the SQLite storage the ported tools run on ([ADR 0003](0003-sqlite-json-records.md)), the environment that runs one call per transaction, the conformance test, and everything after step 1 (tool schemas for the model, agent, retrieval, customer, grader, guardrails, traces).
- So "no tau2 code" now reads: no tau2 package, harness or grader; the tool layer is a credited port.

## Alternatives considered

- **tau2's harness unchanged:** less to learn; most of what I want to practise would be tau2's code.
- **Depend on `banking-support-agent`'s code:** saves work, but ties this project to that one's pace and to paid models. Rejected: this is a separate foundation.
- **My own domain:** full freedom, but writing believable policy and ground truth comes before any engineering. Rejected for now.
