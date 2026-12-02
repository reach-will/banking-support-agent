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
6. **Customer tools write to the same database** as agent tools. Example: in task_016 the customer's tool records a purchase for another user.
7. **Per-task starting data.** 53 tasks merge `initialization_data` into `db.json` before the run. The expected states assume that merge.

## Does not need to match

- **What read tools return.** Reads are not graded. Their output shape affects how well the agent does, not the grade. (Exception: a hidden read tool on the allowlist, see 5.)
- **Search.** Retrieval is entirely mine; tau2's search tools only read.
- **`transfer_to_human_agents`** writes nothing; it only validates the reason. It matters only in the 9 `ACTION` tasks.

## `ACTION` tasks (9) are stricter

They check the calls, not the database: each expected call must match one of the agent's calls on every argument, or on those listed in `compare_args` (tau2's `Action.compare_with_tool_call`). Exact equality, so argument types and spelling matter.

## Known bad task

task_083: all 4 correct dispute calls fail in tau2 (`missing 1 required positional argument: 'customer_max_liability_amount'`), so the expected state has only the verification record. An agent that files the disputes correctly fails. Excluded from reported results, with this note as the reason.

## How it is enforced

A conformance test: for every task, run the correct calls through my tools from the task's starting state and compare the result with `data/expected_states/`, row by row. A task's grade means something only while its conformance check passes.
