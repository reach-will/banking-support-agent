# Evaluation

## Scenarios and correct outcomes

The 97 scenarios come from τ²-bench's banking domain. Each one has:

- instructions for a simulated customer (who they are, what they want, what they will and won't accept),
- the documents needed to solve it (median 10),
- the correct outcome, stored as the list of tool calls a correct agent makes.

The correct calls are a reference path, not the only valid one. For 87 scenarios the grade is the bank's final database: any sequence of calls that leaves the database in the same state passes. 9 scenarios are graded on the calls themselves (handing off to a human with the right reason, using the right hidden tool), and 1 adds an LLM-judged statement.

## Expected end states

Each scenario's correct calls were run once through τ²-bench's own environment and the resulting database saved (`data/expected_states/`), together with τ²-bench's hash of the database before and after. Grading compares the agent's final database with that saved state, row by row and type-exact (`1` and `1.0` differ, as they do in τ²-bench's hash), and lists the rows and fields that differ.

## The conformance test

A grade only means something if this project's tools behave exactly like τ²-bench's. `tests/test_conformance.py` checks that for every scenario:

1. **End state:** the correct calls, run through this project's tools from the scenario's starting database, produce the saved end state, row by row.
2. **Hash:** the starting and final databases hash to the values τ²-bench recorded, an independent check on the saved states.
3. **Outputs:** every call returns exactly the text τ²-bench's tool returns, which is what the agent reads.

All 97 scenarios pass all three, in CI on every push. The test was also checked the other way: deliberately dropping record updates in the storage layer makes 48 scenarios fail.

## What has to match beyond tool names

Matching tool names and arguments is not enough; the stored effects must match too:

- **Values as written.** Some fields are stored exactly as typed (`"$0.00"` as text, `2500` as an integer), and some records lack fields others have.
- **Generated IDs** are hashes of the call's arguments, so the same call always creates the same record ID.
- **A fixed clock.** "Now" is 2025-11-14 03:40:00 in every scenario.
- **Numbers in hidden-tool arguments are read as floats**, so `33` and `33.0` give the same ID and stored value.
- **Hidden tools leave a trace.** Calling one logs a row when it changes data, or when the scenario's correct path calls that read-only tool (so a required check can't be skipped, while extra checks aren't penalised). Handing a tool to the customer also logs a row.
- **Partial changes survive errors.** If a tool fails halfway, the changes it already made stay, and the error is returned to the caller as text.
- **The customer's tools change the same database** as the agent's.
- **Per-scenario starting data** (53 scenarios) is merged into the base database before the conversation.

## Known issue

Scenario 083: all four correct dispute calls fail inside τ²-bench itself (a required argument is missing from the reference calls), so its expected state contains only the identity check. An agent that files the disputes correctly would fail it. It is excluded from reported results.
