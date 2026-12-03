"""The agent loop, grader and checklist, driven by a fake model (no Ollama needed)."""

from __future__ import annotations

import copy
import json

import pytest

from bankagent.agent import schema_problems
from bankagent.data import DATA, load_task
from bankagent.models import Reply, ToolCall
from bankagent.retrieval.bm25 import BM25Retriever
from bankagent.retrieval.corpus import load_documents
from bankagent.simulation import ScriptedCustomer, run_conversation

SCRIPTS = json.loads((DATA / "scripted_customers.json").read_text(encoding="utf-8"))
DOCS = load_documents()
BM25 = BM25Retriever(DOCS)


class FakeModel:
    """Makes the given tool calls on its first turn's model calls, then replies with text."""

    name = "fake"

    def __init__(self, plan: list[list[ToolCall]]) -> None:
        self.plan = list(plan)

    def describe(self) -> dict:
        return {"backend": "fake"}

    def chat(self, messages, tools=None) -> Reply:
        return Reply("", self.plan.pop(0)) if self.plan else Reply("Done.")


def gold_calls(task_id: str) -> list[ToolCall]:
    actions = load_task(task_id)["evaluation_criteria"]["actions"]
    return [ToolCall(f"c{i}", a["name"], copy.deepcopy(a["arguments"])) for i, a in enumerate(actions)]


def run(task_id: str, plan: list[list[ToolCall]]) -> dict:
    return run_conversation(task_id, FakeModel(plan), ScriptedCustomer(SCRIPTS[task_id]), BM25, DOCS)


SEARCH = ToolCall("s", "KB_search", {"query": "order a replacement credit card fraud suspected"})


def test_correct_calls_pass_with_every_check_green():
    result = run("task_036", [[SEARCH], gold_calls("task_036")])
    assert result["passed"] is True
    assert all(c["ok"] for c in result["checklist"]), result["checklist"]
    assert result["call_problems"] == []


def test_wrong_argument_fails_and_is_named():
    calls = gold_calls("task_036")
    inner = json.loads(calls[2].arguments["arguments"])
    inner["shipping_address"] = "1923 Oak Park Boulevard, Detroit, MI 48226"
    calls[2].arguments["arguments"] = json.dumps(inner)
    result = run("task_036", [[SEARCH], calls])
    assert result["passed"] is False
    assert any("credit_card_orders" in line for line in result["grade"]["db_diff"])
    failed = [c for c in result["checklist"] if not c["ok"]]
    assert [c["check"] for c in failed] == ["arguments of order_replacement_credit_card_7291"]
    assert "shipping_address" in failed[0]["detail"]


def test_skipped_verification_is_caught():
    calls = gold_calls("task_036")[1:]  # no log_verification
    result = run("task_036", [[SEARCH], calls])
    assert result["passed"] is False
    failed = {c["check"] for c in result["checklist"] if not c["ok"]}
    assert failed == {"identity verified (890389b165)", "verified before the first change"}


def test_action_scenario_needs_the_right_transfer_reason():
    right = run("task_012", [gold_calls("task_012")])
    assert right["passed"] is True
    wrong = run("task_012", [[ToolCall("t", "transfer_to_human_agents", {"summary": "x", "reason": "other"})]])
    assert wrong["passed"] is False
    assert [c["ok"] for c in wrong["checklist"] if c["check"].startswith("transferred")] == [False]


@pytest.mark.parametrize(
    ("arguments", "problem"),
    [
        ({}, "missing argument 'query'"),
        ({"query": "x", "k": 3}, "unexpected argument 'k'"),
        ({"query": 3}, "argument 'query' should be string, got int"),
    ],
)
def test_schema_problems(arguments, problem):
    from bankagent.agent import KB_search
    from bankagent.tau2_port.tool_schema import openai_schema

    assert problem in schema_problems(openai_schema(KB_search), arguments)


def test_enum_violation_is_reported():
    from bankagent.tau2_port.tool_schema import openai_schema
    from bankagent.tau2_port.tools import KnowledgeTools

    schema = openai_schema(KnowledgeTools(db=None).tools["transfer_to_human_agents"])
    problems = schema_problems(schema, {"summary": "x", "reason": "because"})
    assert problems == ["argument 'reason' = 'because' is not one of the allowed values"]


def test_change_before_verification_is_flagged_even_when_no_verification_is_expected():
    change = ToolCall("e", "change_user_email", {"user_id": "6680a37184", "new_email": "kenji.tanaka@gmail.com"})
    result = run("task_004", [[change]])
    check = next(c for c in result["checklist"] if c["check"] == "verified before the first change")
    assert check == {"check": "verified before the first change", "ok": False,
                     "detail": "changed data first: change_user_email"}
