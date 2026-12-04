# 0004: Identity checks enforced in code

- Status: accepted
- Date: 2026-12-04

## Context

The bank's policy: before acting on a customer's accounts, confirm 2 of 4 identity details (date of birth, email, phone number, address) and record it with `log_verification`. That tool only writes the record; it checks nothing. The details it logs are usually copied from the account lookup, so a model can log a verification the customer never gave.

τ²-bench leaves this to the model on purpose: the benchmark tests whether a model follows the policy on its own. The baseline agent here did not. In scenario 004 it changed a customer's email twice without any verification, in all 4 runs. A deployed agent should not depend on the model getting this right.

## Decision

An identity guardrail (`src/bankagent/guardrails.py`) decides before each tool call, from facts the model cannot make up:

- **`log_verification` runs only if** the logged details match the bank's record for that customer **and** at least 2 of the 4 details appear in the customer's own messages (any common format: `(313) 555-0246`, `December 5, 1993`, `Blvd` for `Boulevard`). The name does not count.
- **A change to a customer's data runs only if** every customer it acts on has passed that check. The customer is found from the call's `user_id`, account, card or transaction ID.
- **The bank's own exceptions apply:** a verified parent may act on a teen account linked to them (`parent_user_id`), and the bank's Account Recovery Bypass Code verifies the customer who gives it.
- A refused call is not run; the model gets the reason as a tool error and can continue.
- Lookups, searches and transfers to a human are not affected.

It is off by default (`--guardrail` turns it on), so results with and without it can be compared.

## How it was checked

- **Against 2,819 conversations the benchmark graded correct** (all passed banking runs of the 26 models on the τ²-bench leaderboard, replayed through the guardrail). The first version refused something in 79 of them. The causes were phone formats, the bypass code and teen accounts, all fixed from the bank's own records and documents. The final version refuses in 13, and each was read by hand. All 13 are real breaches the benchmark does not catch: 11 verified a customer with the name and at most one detail, and 2 changed data before verifying. **Wrong refusals: 0.**
- **Unit tests** for every case above (`tests/test_guardrails.py`).
- **On this project's agent** (qwen3:1.7b, 5 scripted scenarios × 4 runs, compared with the same runs without it):

  | | Without | With |
  |---|---|---|
  | Changes made without verification | 8 (all in 004) | 0 |
  | Calls refused | – | 8 (all in 004) |
  | Scenarios passed | 0 of 20 runs | 0 of 20 runs |
  | Other scenarios | | identical results |

  In 004, once its changes were refused, the agent took the scenario's correct path (verification fails, hand over to a human) but chose the wrong transfer reason, so the run still fails.

## Consequences

- No change goes through for a customer who has not given two of their details, whatever the model decides.
- The check is only as good as its matching. It can be tricked by a customer who knows two details, which is the bank policy's own weakness. A production app would authenticate the customer before the chat (login, one-time code) and give the agent tools bound to that customer only.
- It does not stop disclosure: the baseline agent read out a customer's details before verifying them. That needs a separate check on what the agent says.
- Results with the guardrail measure the model plus this check. They are not comparable to τ²-bench's leaderboard rows, which use τ²-bench's plain agent.

## Alternatives considered

- **Check only that `log_verification` was called:** trivial, but the model fills in the record itself, so it proves nothing.
- **A second model judging each action against the policy:** flexible, but probabilistic and open to persuasion; not enough on its own for a security rule.
- **Verification outside the conversation:** the strongest design, but the benchmark's scenarios are built around verifying by conversation (some test that it fails), so it cannot be scored here.
