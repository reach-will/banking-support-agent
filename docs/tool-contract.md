# The tool contract: what must match tau2 beyond signatures

Keeping tau2's tool names and arguments is necessary, not sufficient. Grading compares the **database end state**, so my tools must also have tau2's **effects**. Checked in tau2 at `eb922f2` and in `banking-support-agent/docs/expected-states.md`.

## Must match

1. **What each write stores, field by field.** Same fields, same formats, same types. tau2 writes some values as typed in (e.g. `current_holdings` as `"$0.00"`, `requested_increase_amount` as `2500`), and some records lack fields others have. Store what tau2 stores, not a cleaned-up version.
2. **Generated IDs.** IDs are computed from the call's arguments (`generate_*_id` in tau2's `utils.py`), so the same call must produce the same ID.
3. **The clock.** "Now" is fixed at 2025-11-14 03:40:00 (`get_now`). Any timestamp a tool writes uses it.
4. **Error behaviour.** A call tau2 rejects must change nothing in my tools either, and return an error to the caller. Example: task_051 resubmits a request whose ID already exists, and tau2 returns `Error: A similar request may already exist.`
5. **Hidden ("discoverable") tools leave rows behind.**
   - Unlocking (`unlock_discoverable_agent_tool`) is kept in memory, not in the database.
   - Calling a hidden tool (`call_discoverable_agent_tool`) writes a log row to `agent_discoverable_tools` when the tool changes data, **or** when it is on a read-log allowlist. tau2 builds that allowlist per task from the task's correct calls (`read_log_allowlist`, `tau2/runner/build.py`). So for some read-only hidden tools, whether a row is written depends on the task.
   - Giving a tool to the customer (`give_discoverable_user_tool`) writes a row to `user_discoverable_tools`.
6. **Per-task tool settings.** Four tasks put a `task_config` record in their starting data; a dispute tool reads `dispute_settings` from it.
7. **Numbers in hidden-tool arguments become floats.** `call_discoverable_agent_tool` parses its JSON `arguments` with `parse_int=float`, so `33` and `33.0` give the same ID and the same stored value.
8. **Partial writes survive exceptions.** tau2's database is an in-memory dict: if a tool raises halfway, its earlier changes stay. My storage keeps them too (the session saves even when the call raises), and the exception becomes `"Error: <message>"`, as in tau2's `get_response`.
9. **Customer tools write to the same database** as agent tools. Example: in task_016 the customer's tool records a purchase for another user.
10. **Per-task starting data.** 53 tasks merge `initialization_data` into `db.json` before the run. The expected states assume that merge.

## Odd but kept

- **Hidden tools can be called by name directly.** tau2's `use_tool` accepts any tool on the toolkit, hidden ones included, and a direct call skips the unlock check and the call log. My environment behaves the same. The agent is never shown hidden tools' schemas, so a direct call means the model guessed a name; the agent loop should flag it.

## Does not need to match

- **What read tools return.** Reads are not graded. Their output shape affects how well the agent does, not the grade. (Exception: a hidden read tool on the allowlist, see 5.)
- **Search.** Retrieval is entirely mine; tau2's search tools only read.
- **`transfer_to_human_agents`** writes nothing; it only validates the reason. It matters only in the 9 `ACTION` tasks.

## `ACTION` tasks (9) are stricter

They check the calls, not the database: each expected call must match one of the agent's calls on every argument, or on those listed in `compare_args` (tau2's `Action.compare_with_tool_call`). Exact equality, so argument types and spelling matter.

## Known bad task

task_083: all 4 correct dispute calls fail in tau2 (`missing 1 required positional argument: 'customer_max_liability_amount'`), so the expected state has only the verification record. An agent that files the disputes correctly fails. Excluded from reported results, with this note as the reason.

## How it is enforced

`tests/test_conformance.py`, for every task:

- **End state, row by row:** run the correct calls through my environment from the task's starting state and compare with `data/expected_states/`, type-exact (`1` vs `1.0` and `True` vs `1` differ, as in tau2's hash). A failure lists the differing rows and fields.
- **tau2's own hash:** my start and end states hash to the `start_hash` and `expected_hash` tau2 recorded, an independent check on the saved row changes.
- **Outputs:** every call returns exactly tau2's text. Not graded, but it is what the agent reads.

Status 2026-12-02: all 97 tasks pass all three. Checked that the test can fail: dropping updates in the storage layer fails 48 tasks; an empty read-log allowlist fails 54.
