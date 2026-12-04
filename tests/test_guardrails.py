"""The identity guardrail: what counts as a detail the customer gave, and which calls it refuses."""

from __future__ import annotations

import copy
import json

import pytest

from bankagent.data import DATA, load_task, task_start_state
from bankagent.guardrails import BYPASS_CODES, IdentityGuardrail, details_said
from bankagent.models import Reply, ToolCall
from bankagent.retrieval.bm25 import BM25Retriever
from bankagent.retrieval.corpus import load_documents
from bankagent.simulation import ScriptedCustomer, run_conversation
from bankagent.tau2_port.toolkit import ToolType
from bankagent.tau2_port.tools import KnowledgeTools

SCRIPTS = json.loads((DATA / "scripted_customers.json").read_text(encoding="utf-8"))
DOCS = load_documents()
BM25 = BM25Retriever(DOCS)
_TOOLS = KnowledgeTools(db=None)
WRITE = {n for n in _TOOLS.tools if _TOOLS.tool_type(n) == ToolType.WRITE} | {
    n for n in _TOOLS.get_discoverable_tools() if _TOOLS.tool_type(n) == ToolType.WRITE}

FATIMA = task_start_state(load_task("task_036"))["users"]["890389b165"]
# 1923 Oak Park Boulevard, Detroit, MI 48226 | coffeelover_fati@protonmail.com | 313-555-0246 | 12/05/1993


@pytest.mark.parametrize("said", [
    "my phone is 313-555-0246", "(313) 555-0246", "3135550246", "+1 313.555.0246",
    "Phone: 313-555-0246  3) For the increase amount",  # followed by another number
])
def test_phone_in_any_format(said):
    assert details_said(FATIMA, [said]) == ["phone_number"]


@pytest.mark.parametrize("said", ["12/05/1993", "12-5-1993", "December 5, 1993", "Dec 5th 1993",
                                  "5th of December 1993", "1993-12-05"])
def test_date_of_birth_in_any_format(said):
    assert details_said(FATIMA, [f"I was born {said}"]) == ["date_of_birth"]


def test_address_needs_number_and_street_name_but_not_the_suffix_form():
    assert details_said(FATIMA, ["I live at 1923 Oak Park Blvd in Detroit"]) == ["address"]
    assert details_said(FATIMA, ["I live on Oak Park Boulevard"]) == []


def test_email_ignores_case_and_name_does_not_count():
    assert details_said(FATIMA, ["Fatima Al-Hassan, Coffeelover_Fati@Protonmail.com"]) == ["email"]


def test_non_us_phone_number():
    lachlan = task_start_state(load_task("task_095"))["users"]["lm83h7k2p5"]
    assert details_said(lachlan, ["DOB: 08/14/1983 - Phone number: 0412-555-947"]) == ["date_of_birth", "phone_number"]


# --- decisions -------------------------------------------------------------------


def guard(task_id: str) -> IdentityGuardrail:
    state = task_start_state(load_task(task_id))
    return IdentityGuardrail(lambda: state, WRITE)


def verification(record: dict) -> dict:
    return {**{k: record[k] for k in ("name", "user_id", "address", "email", "phone_number", "date_of_birth")},
            "time_verified": "2025-11-14 03:40:00 EST"}


def test_verification_needs_two_details_from_the_customer():
    g = guard("task_036")
    assert "1 of the 4" in g.check("log_verification", verification(FATIMA), ["I'm Fatima, 313-555-0246"])
    assert g.check("log_verification", verification(FATIMA), ["313-555-0246, coffeelover_fati@protonmail.com"]) is None


def test_verification_must_match_the_bank_record():
    logged = verification(FATIMA) | {"address": "2500 Woodward Avenue, Suite 300, Detroit, MI 48201"}
    reason = guard("task_036").check("log_verification", logged, ["313-555-0246, coffeelover_fati@protonmail.com"])
    assert "address" in reason


def test_change_waits_for_verification_of_that_customer():
    g = guard("task_036")
    order = {"agent_tool_name": "order_replacement_credit_card_7291",
             "arguments": json.dumps({"credit_card_account_id": "cc_890389b165_silver", "user_id": "890389b165",
                                      "shipping_address": "x", "reason": "fraud"})}
    assert "890389b165" in g.check("call_discoverable_agent_tool", order, [])
    g.record("log_verification", verification(FATIMA), succeeded=True)
    assert g.check("call_discoverable_agent_tool", order, []) is None


def test_lookups_and_transfers_are_not_affected():
    g = guard("task_036")
    assert g.check("get_user_information_by_name", {"customer_name": "Fatima Al-Hassan"}, []) is None
    assert g.check("transfer_to_human_agents", {"summary": "x", "reason": "other"}, []) is None


def test_verified_parent_can_act_on_a_teen_account():
    g = guard("task_089")
    g.record("log_verification", {"user_id": "dm42f8c3a7"}, succeeded=True)
    teen_card = {"agent_tool_name": "freeze_debit_card_3892", "arguments": json.dumps({"card_id": "dbc_9c3e7f1b5d2a"})}
    assert g.check("call_discoverable_agent_tool", teen_card, []) is None


def test_bypass_code_verifies_the_customer_who_gives_it():
    code = next(iter(BYPASS_CODES))
    logged = {f: code for f in ("name", "user_id", "address", "email", "phone_number", "date_of_birth")}
    g = guard("task_005")
    assert "not given" in g.check("log_verification", logged, ["please change my email"])
    assert g.check("log_verification", logged, [f"The code is **{code}**."]) is None
    g.record("log_verification", logged, succeeded=True)
    assert g.check("change_user_email", {"user_id": "6680a37184", "new_email": "k@x.com"}, []) is None


# --- in a conversation -----------------------------------------------------------


class FakeModel:
    name = "fake"

    def __init__(self, plan):
        self.plan = list(plan)

    def describe(self):
        return {"backend": "fake"}

    def chat(self, messages, tools=None):
        return Reply("", self.plan.pop(0)) if self.plan else Reply("Done.")


def gold_calls(task_id):
    actions = load_task(task_id)["evaluation_criteria"]["actions"]
    return [ToolCall(f"c{i}", a["name"], copy.deepcopy(a["arguments"])) for i, a in enumerate(actions)]


def run(task_id, plan, guardrail):
    return run_conversation(task_id, FakeModel(plan), ScriptedCustomer(SCRIPTS[task_id]), BM25, DOCS,
                            guardrail=guardrail)


def test_correct_run_is_untouched_by_the_guardrail():
    # the customer gives phone and email in message 2; the agent acts after it
    result = run("task_036", [[], gold_calls("task_036")], guardrail=True)
    assert result["passed"] is True
    assert result["refusals"] == [] and result["rule_breaks"] == []


def test_change_without_verification_is_refused_and_counted_when_not():
    change = [ToolCall("e", "change_user_email", {"user_id": "6680a37184", "new_email": "kenji.tanaka@gmail.com"})]
    without = run("task_004", [change], guardrail=False)
    assert [b["name"] for b in without["rule_breaks"]] == ["change_user_email"]
    with_guard = run("task_004", [change], guardrail=True)
    assert [r["name"] for r in with_guard["refusals"]] == ["change_user_email"]
    assert with_guard["rule_breaks"] == []
    tool = next(e for e in with_guard["transcript"] if e["role"] == "tool")
    assert tool["error"] and "refused by the identity check" in tool["output"]
    # a refused call changed nothing, so it is not "a change before verification"
    assert not any(c["check"] == "verified before the first change" for c in with_guard["checklist"])
