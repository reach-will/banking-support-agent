# 0001: Data and tools from τ²-bench

- Status: accepted
- Date: 2026-12-02

## Context

A support agent needs a realistic domain to work in: policies, customer records, and cases with known correct outcomes. Writing that from scratch would take weeks and would produce ground truth no one else has checked.

τ²-bench's banking domain has a 698-document policy knowledge base, a bank database, and 97 customer scenarios, each with its correct outcome. The benchmark also ships a full harness (agent, simulated customer, grader); with it, only the agent could be built here.

In τ²-bench, a scenario's correct outcome is stored as tool calls, not as a database. Its grader replays those calls through τ²-bench's tool code and compares database hashes, so the expected end state depends on how its tools behave.

## Decision

- **Use τ²-bench's data, not its harness.** The documents, database and scenarios are copied unchanged into `data/tau2_banking/`. The agent, simulated customer, grader, retrieval and storage are this project's own.
- **Freeze the expected end states.** Each scenario's correct calls were run once through τ²-bench's environment and the results saved in `data/expected_states/`. τ²-bench is not a dependency.
- **Port the tool logic.** The bank's tools (68 tools, about 4,700 lines of business rules) are ported from τ²-bench, credited under its MIT licence, in `src/bankagent/tau2_port/`. Only imports changed. They run on this project's storage ([0003](0003-sqlite-json-records.md)), and the conformance test ([evaluation](../evaluation.md)) proves they reach the expected states.

## Consequences

- Every scenario has a trustworthy grade from the start, and work goes into the agent, retrieval and evaluation rather than into bank rules.
- The tool interface is fixed by the ground truth. A redesigned tool layer would need the correct calls translated, with the conformance test proving the translation.
- Results come from this project's harness and are not τ²-bench leaderboard numbers.

## Alternatives considered

- **τ²-bench's harness as is:** quickest, but only the agent would be this project's work.
- **Rewriting the tools from their descriptions:** days of work on bank rules, with many subtle mismatches to chase.
- **An invented domain:** full freedom, but believable policies and correct outcomes would have to be written and checked first.
