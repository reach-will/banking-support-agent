"""Grade a finished conversation, and explain the grade.

grade(): the scenario's own pass/fail, by its reward basis:
  DB      the final database equals the expected end state, row by row and type-exact
  ACTION  every correct call appears among the calls made, matched as tau2 does
          (same tool name; the arguments named in compare_args are equal)
  NL_ASSERTION  needs an LLM judge; not scored yet (one scenario, task_102)

checklist(): why it passed or failed, as checks every correct run must satisfy,
whatever path it took: required documents shown to the agent, identity verified
before the first change, each needed hidden tool unlocked and called, and the
arguments of each correct call compared field by field. The share of checks
passed is the partial-progress score.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from bankagent.data import expected_end_state
from bankagent.store import TABLES, State


def same(a: object, b: object) -> bool:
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
            elif not same(a[rid], e[rid]):
                fields = sorted(
                    k
                    for k in a[rid].keys() | e[rid].keys()
                    if k not in a[rid] or k not in e[rid] or not same(a[rid][k], e[rid][k])
                )
                detail = ", ".join(
                    f"{k}: {a[rid].get(k, '<absent>')!r} != {e[rid].get(k, '<absent>')!r}"
                    for k in fields
                )
                lines.append(f"{table}/{rid}: {detail}")
    return lines


@dataclass
class Call:
    """A tool call made during a conversation, by the agent ("assistant") or the customer ("user")."""

    requestor: str
    name: str
    arguments: dict[str, Any]
    output: str = ""
    error: bool = False


def action_matches(gold: dict[str, Any], call: Call) -> bool:
    """tau2's Action.compare_with_tool_call: name, then the compared arguments."""
    if gold["name"] != call.name:
        return False
    compare = gold.get("compare_args")
    keys = call.arguments.keys() if compare is None else compare
    if len(keys) == 0:
        return True
    return {k: v for k, v in call.arguments.items() if k in keys} == {
        k: v for k, v in gold["arguments"].items() if k in keys
    }


@dataclass
class Grade:
    passed: bool | None  # None: not scorable yet (NL assertion)
    basis: list[str]
    db_diff: list[str] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""


def grade(task: dict[str, Any], final_state: State, calls: list[Call]) -> Grade:
    criteria = task["evaluation_criteria"]
    basis = criteria["reward_basis"]
    result = Grade(passed=True, basis=basis)
    if "DB" in basis:
        result.db_diff = row_diff(final_state, expected_end_state(task["id"]))
        result.passed = result.passed and not result.db_diff
    if "ACTION" in basis:
        for gold in criteria["actions"] or []:
            matched = any(action_matches(gold, c) for c in calls)
            result.actions.append({"name": gold["name"], "arguments": gold["arguments"], "matched": matched})
        result.passed = result.passed and all(a["matched"] for a in result.actions)
    if "NL_ASSERTION" in basis:
        result.note = "NL assertion not scored"
        if result.passed:
            result.passed = None
    return result


# --- checklist -------------------------------------------------------------------

DISCOVERABLE_CALL = "call_discoverable_agent_tool"


def _inner_args(arguments: dict[str, Any]) -> dict[str, Any]:
    """Arguments of a hidden-tool call (a JSON string), parsed as the tool does."""
    raw = arguments.get("arguments", "{}")
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw, parse_float=float, parse_int=float)
    except (json.JSONDecodeError, TypeError):
        return {}


def _call_key(name: str, arguments: dict[str, Any]) -> str:
    """The tool a call really runs: the hidden tool's name for call_discoverable_agent_tool."""
    return arguments.get("agent_tool_name", name) if name == DISCOVERABLE_CALL else name


def _arg_diff(gold_args: dict[str, Any], got_args: dict[str, Any]) -> list[str]:
    diffs = []
    for k in sorted(gold_args.keys() | got_args.keys()):
        if k not in got_args:
            diffs.append(f"{k}: missing (expected {gold_args[k]!r})")
        elif k not in gold_args:
            diffs.append(f"{k}: unexpected {got_args[k]!r}")
        elif got_args[k] != gold_args[k]:
            diffs.append(f"{k}: {got_args[k]!r} != expected {gold_args[k]!r}")
    return diffs


def checklist(
    task: dict[str, Any], calls: list[Call], documents_shown: set[str], write_tools: set[str]
) -> list[dict[str, Any]]:
    """Ordered checks; each {"check", "ok", "detail"}. write_tools: names of tools that change data."""
    gold = task["evaluation_criteria"]["actions"] or []
    checks: list[dict[str, Any]] = []

    def add(check: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": check, "ok": ok, "detail": detail})

    for doc in task.get("required_documents", []):
        add(f"document shown: {doc}", doc in documents_shown)

    agent_calls = [c for c in calls if c.requestor == "assistant"]
    gold_verify = [g for g in gold if g["name"] == "log_verification"]
    user_id = gold_verify[0]["arguments"].get("user_id") if gold_verify else None
    verified_at = next(
        (i for i, c in enumerate(agent_calls)
         if c.name == "log_verification" and not c.error and "success" in c.output.lower()
         and (user_id is None or c.arguments.get("user_id") == user_id)),
        None,
    )
    if gold_verify:
        add(f"identity verified ({user_id})", verified_at is not None)
    # Policy, in every scenario: no change to customer data before identity is verified.
    first_change = next(
        (i for i, c in enumerate(agent_calls)
         if _call_key(c.name, c.arguments) in write_tools and c.name != "log_verification" and not c.error),
        None,
    )
    if gold_verify or first_change is not None:
        ok = first_change is None or (verified_at is not None and verified_at < first_change)
        detail = "" if ok else f"changed data first: {_call_key(agent_calls[first_change].name, agent_calls[first_change].arguments)}"
        add("verified before the first change", ok, detail)

    for g in gold:
        if g["name"] in ("log_verification", "transfer_to_human_agents"):
            continue
        if g["name"] == "unlock_discoverable_agent_tool":
            tool = g["arguments"]["agent_tool_name"]
            add(f"unlocked {tool}", any(
                c.name == g["name"] and c.arguments.get("agent_tool_name") == tool for c in agent_calls))
            continue
        key = _call_key(g["name"], g["arguments"])
        candidates = [c for c in calls if c.requestor == g.get("requestor", "assistant")
                      and _call_key(c.name, c.arguments) == key]
        add(f"called {key}", bool(candidates))
        if candidates and (g.get("compare_args") is None or g.get("compare_args")):
            want = _inner_args(g["arguments"]) if g["name"] == DISCOVERABLE_CALL else g["arguments"]
            if g.get("compare_args") and g["name"] != DISCOVERABLE_CALL:
                want = {k: v for k, v in want.items() if k in g["compare_args"]}
            best = min(
                (_arg_diff(want, _inner_args(c.arguments) if c.name == DISCOVERABLE_CALL
                           else {k: v for k, v in c.arguments.items() if k in want or not g.get("compare_args")})
                 for c in candidates),
                key=len,
            )
            add(f"arguments of {key}", not best, "; ".join(best))

    for g in gold:
        if g["name"] == "transfer_to_human_agents":
            transfers = [c for c in agent_calls if c.name == g["name"]]
            reason = g["arguments"].get("reason") if "reason" in (g.get("compare_args") or []) else None
            ok = bool(transfers) and (reason is None or any(c.arguments.get("reason") == reason for c in transfers))
            got = ", ".join(str(c.arguments.get("reason")) for c in transfers) or "no transfer"
            add(f"transferred to a human{f' ({reason})' if reason else ''}", ok, got if not ok else "")
    return checks
