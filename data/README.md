# Data

Read-only: code reads these files and never writes them.

`scripted_customers.json` is this project's own: fixed customer messages for 5 scenarios, written from each scenario's customer script (the first message is the script's opening line). It drives the agent with a predictable customer while debugging.

## `tau2_banking/`

Copied unchanged from [τ²-bench](https://github.com/sierra-research/tau2-bench), commit `eb922f20204e3ed2e639699c87c6844f294d48e2`, folder `data/tau2/domains/banking_knowledge/` (MIT licence, in `tau2_banking/LICENSE`). The banking data is identical in release `v1.0.1`.

| Path | Contents |
|---|---|
| `db.json` | The bank's starting database (17 tables) |
| `documents/` | 698 policy documents (`id`, `title`, `content`) |
| `tasks/` | 97 customer scenarios, one file each |
| `prompts/` | τ²-bench's system-prompt templates, kept for reference |

Not copied: `tasks.json`, an older combined file that differs from `tasks/` in 13 scenarios (τ²-bench itself loads `tasks/`), and the voice scenarios.

## `expected_states/`

The database each scenario should end in. For every scenario, the correct calls were run once through τ²-bench's own environment at the commit above, with the scenario's starting data and the same logging rules a run uses. Each file holds the calls with τ²-bench's output, the records that changed (whole records; `null` means deleted), and τ²-bench's database hash before and after. `manifest.json` records the commit.

## What a scenario contains

| Key | Use |
|---|---|
| `user_scenario` | Instructions for the simulated customer |
| `initial_state.initialization_data` | Records merged into the base database before the conversation (53 scenarios), under `agent_data` and `user_data` |
| `evaluation_criteria.actions` | The correct tool calls |
| `evaluation_criteria.reward_basis` | How it's graded: `DB` (87), `ACTION` (9), `DB` + `NL_ASSERTION` (1) |
| `required_documents` | IDs of the documents needed to solve it (median 10) |
| `user_tools` | Tools the customer may use; they change the same database |
