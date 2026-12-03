"""Conformance test: this project's tool layer reaches tau2's expected end states.

For every task: start from the task's starting database, run the task's correct
calls through this project's environment (ported tools on SQLite), and compare the final
database with the saved expected state, row by row. A second test compares each
call's output text with tau2's, which the grade does not use but the agent sees.
"""

from __future__ import annotations

import json

import pytest

from bankagent.data import (
    base_notes,
    expected_end_state,
    load_expected,
    load_task,
    read_log_allowlist,
    task_ids,
    task_start_state,
)
from bankagent.environment import BankEnvironment
from bankagent.store import TABLES, Bank, State

TASKS = task_ids()


def run_correct_calls(task_id: str) -> tuple[BankEnvironment, list[str]]:
    task = load_task(task_id)
    bank = Bank.from_state(task_start_state(task), base_notes())
    env = BankEnvironment(bank, read_log_allowlist(task))
    outputs = [
        env.call(call["requestor"], call["name"], call["arguments"]).content
        for call in load_expected(task_id)["calls"]
    ]
    return env, outputs


def _same(a: object, b: object) -> bool:
    """Type-exact equality: 1 vs 1.0 and True vs 1 differ, as in tau2's database hash."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def row_diff(actual: State, expected: State) -> list[str]:
    """Human-readable differences, one line per differing row (type-exact)."""
    lines = []
    for table in TABLES:
        a, e = actual.get(table, {}), expected.get(table, {})
        for rid in sorted(a.keys() | e.keys()):
            if rid not in a:
                lines.append(f"{table}/{rid}: missing (expected {e[rid]})")
            elif rid not in e:
                lines.append(f"{table}/{rid}: unexpected {a[rid]}")
            elif not _same(a[rid], e[rid]):
                fields = sorted(
                    k
                    for k in a[rid].keys() | e[rid].keys()
                    if k not in a[rid] or k not in e[rid] or not _same(a[rid][k], e[rid][k])
                )
                detail = ", ".join(
                    f"{k}: {a[rid].get(k, '<absent>')!r} != {e[rid].get(k, '<absent>')!r}"
                    for k in fields
                )
                lines.append(f"{table}/{rid}: {detail}")
    return lines


def test_start_state_loads_unchanged():
    """The store gives back exactly what was loaded, for every task's start state."""
    for task_id in TASKS:
        start = task_start_state(load_task(task_id))
        dumped = Bank.from_state(start).dump()
        assert row_diff(dumped, start) == [], task_id


def test_row_diff_is_type_exact():
    assert row_diff({"users": {"1": {"x": 1}}}, {"users": {"1": {"x": 1.0}}}) == [
        "users/1: x: 1 != 1.0"
    ]
    assert row_diff({"users": {"1": {"x": True}}}, {"users": {"1": {"x": 1}}}) != []


@pytest.mark.parametrize("task_id", TASKS)
def test_correct_calls_reach_expected_state(task_id: str):
    env, _ = run_correct_calls(task_id)
    diff = row_diff(env.bank.dump(), expected_end_state(task_id))
    assert diff == [], "\n".join(diff)


@pytest.mark.parametrize("task_id", TASKS)
def test_hashes_match_tau2(task_id: str):
    """Independent of the saved row changes: tau2's own hash of start and end state."""
    expected = load_expected(task_id)
    start = Bank.from_state(task_start_state(load_task(task_id)), base_notes())
    assert start.tau2_hash() == expected["start_hash"]
    env, _ = run_correct_calls(task_id)
    assert env.bank.tau2_hash() == expected["expected_hash"]


@pytest.mark.parametrize("task_id", TASKS)
def test_correct_calls_give_tau2_outputs(task_id: str):
    _, outputs = run_correct_calls(task_id)
    for call, output in zip(load_expected(task_id)["calls"], outputs):
        assert output == call["output"], f"{call['name']}({call['arguments']})"
