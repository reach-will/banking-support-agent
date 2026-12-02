"""Reading the copied tau2 data: database, tasks, expected states."""

from __future__ import annotations

import copy
import json
from functools import cache
from pathlib import Path
from typing import Any

from bankagent.store import TABLES, State

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TAU2 = DATA / "tau2_banking"
EXPECTED = DATA / "expected_states"


@cache
def _base_db() -> tuple[State, dict[str, str]]:
    raw = json.loads((TAU2 / "db.json").read_text(encoding="utf-8"))
    unknown = set(raw) - set(TABLES)
    if unknown:
        raise ValueError(f"db.json has tables the store doesn't know: {sorted(unknown)}")
    state = {name: dict(body.get("data") or {}) for name, body in raw.items()}
    notes = {name: body.get("notes", "") for name, body in raw.items()}
    return state, notes


def base_state() -> State:
    return copy.deepcopy(_base_db()[0])


def base_notes() -> dict[str, str]:
    return dict(_base_db()[1])


def task_ids() -> list[str]:
    return sorted(p.stem for p in (TAU2 / "tasks").glob("task_*.json"))


@cache
def _task(task_id: str) -> dict[str, Any]:
    return json.loads((TAU2 / "tasks" / f"{task_id}.json").read_text(encoding="utf-8"))


def load_task(task_id: str) -> dict[str, Any]:
    return copy.deepcopy(_task(task_id))


def _deep_update(target: dict, update: dict) -> None:
    """Recursive update, as tau2's ``update_pydantic_model_with_dict`` (addict)."""
    for key, value in update.items():
        if key in target and isinstance(target[key], dict) and isinstance(value, dict):
            _deep_update(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


def task_start_state(task: dict[str, Any]) -> State:
    """The database a task starts from.

    tau2 merges ``initialization_data.agent_data`` and then ``user_data`` into
    the database with a recursive update; both sides share one database in this
    domain. tau2's ``InitializationData`` model drops any other key (tasks 058
    and 059 carry such keys), so they are ignored here too.
    """
    raw = {name: {"data": records} for name, records in base_state().items()}
    init = (task.get("initial_state") or {}).get("initialization_data") or {}
    for side in ("agent_data", "user_data"):
        _deep_update(raw, init.get(side) or {})
    unknown = set(raw) - set(TABLES)
    if unknown:
        raise ValueError(f"{task.get('id')}: unknown tables in starting data {sorted(unknown)}")
    return {name: dict(body.get("data") or {}) for name, body in raw.items()}


def read_log_allowlist(task: dict[str, Any]) -> set[str]:
    """Hidden read tools whose calls get logged, as tau2's runner derives it:
    every ``agent_tool_name`` in the task's correct ``call_discoverable_agent_tool`` calls."""
    names = set()
    for action in (task.get("evaluation_criteria") or {}).get("actions") or []:
        if action.get("name") == "call_discoverable_agent_tool":
            name = (action.get("arguments") or {}).get("agent_tool_name")
            if name:
                names.add(name)
    return names


def load_expected(task_id: str) -> dict[str, Any]:
    return json.loads((EXPECTED / f"{task_id}.json").read_text(encoding="utf-8"))


def expected_end_state(task_id: str) -> State:
    """The task's start state with the saved changes applied (``null`` = deleted)."""
    state = task_start_state(load_task(task_id))
    for table, records in load_expected(task_id)["changes"].items():
        for rid, record in records.items():
            if record is None:
                state.setdefault(table, {}).pop(rid, None)
            else:
                state.setdefault(table, {})[rid] = record
    return state
