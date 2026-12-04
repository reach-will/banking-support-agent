"""Run one conversation between a customer and the agent, then grade it.

As in tau2: the agent opens with a fixed greeting, the customer and agent take
turns, and the conversation ends when the customer sends a stop token
(###STOP###, ###TRANSFER###, ###OUT-OF-SCOPE###), or a limit is reached.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from bankagent.agent import Agent
from bankagent.data import base_notes, load_task, read_log_allowlist, task_start_state
from bankagent.environment import BankEnvironment
from bankagent.grading import checklist, grade
from bankagent.guardrails import rule_breaks
from bankagent.models import ChatModel
from bankagent.retrieval import Retriever
from bankagent.retrieval.corpus import Document
from bankagent.store import Bank
from bankagent.tau2_port.agent_prompt import GREETING

STOP_TOKENS = ("###STOP###", "###TRANSFER###", "###OUT-OF-SCOPE###")


class Customer(Protocol):
    def reply(self, agent_message: str) -> str: ...


class ScriptedCustomer:
    """Sends fixed messages in order, one per agent reply; stops when they run out."""

    def __init__(self, messages: list[str]) -> None:
        self.messages = list(messages)

    def reply(self, agent_message: str) -> str:
        return self.messages.pop(0) if self.messages else "###STOP###"


@dataclass
class RunLimits:
    max_agent_turns: int = 30
    max_tool_errors: int = 10


def run_conversation(
    task_id: str,
    model: ChatModel,
    customer: Customer,
    retriever: Retriever,
    documents: tuple[Document, ...],
    *,
    top_k: int = 5,
    limits: RunLimits = RunLimits(),
    guardrail: bool = False,
) -> dict[str, Any]:
    task = load_task(task_id)
    start = task_start_state(task)
    bank = Bank.from_state(start, base_notes())
    env = BankEnvironment(bank, read_log_allowlist(task))
    agent = Agent(model, env, retriever, documents, top_k=top_k, guardrail=guardrail)

    history: list[dict] = [{"role": "assistant", "content": GREETING}]
    transcript: list[dict[str, Any]] = [{"role": "agent", "text": GREETING}]
    calls, problems, searches, model_calls, refusals = [], [], [], [], []
    agent_text, termination = GREETING, "max_agent_turns"
    started = time.perf_counter()

    for _ in range(limits.max_agent_turns):
        message = customer.reply(agent_text)
        transcript.append({"role": "customer", "text": message})
        if any(token in message for token in STOP_TOKENS):
            termination = "customer_stop"
            break
        history.append({"role": "user", "content": message})
        reply, log = agent.take_turn(history)
        calls += log.calls
        problems += log.call_problems
        searches += log.searches
        refusals += log.refusals
        model_calls += log.model_calls
        for c in log.calls:
            transcript.append({"role": "tool", "name": c.name, "arguments": c.arguments,
                               "output": c.output[:2000], "error": c.error})
        if reply is None:
            last_error = log.model_calls[-1]["error"] if log.model_calls else ""
            termination = "agent_error" if last_error else "too_many_calls_in_turn"
            transcript.append({"role": "agent", "error": last_error or "too many tool calls in one turn"})
            break
        transcript.append({"role": "agent", "text": reply})
        agent_text = reply
        if sum(c.error for c in calls) >= limits.max_tool_errors:
            termination = "too_many_errors"
            break

    result = grade(task, bank.dump(), calls)
    checks = checklist(task, calls, agent.documents_shown, agent.write_tools)
    return {
        "task_id": task_id,
        "model": model.describe(),
        "top_k": top_k,
        "guardrail": guardrail,
        "termination": termination,
        "passed": result.passed,
        "grade": asdict(result),
        "checklist": checks,
        "progress": round(sum(c["ok"] for c in checks) / len(checks), 3) if checks else None,
        "call_problems": problems,
        "refusals": refusals,
        "rule_breaks": rule_breaks(start, transcript, agent.write_tools),
        "searches": searches,
        "documents_shown": sorted(agent.documents_shown),
        "usage": {
            "model_calls": len(model_calls),
            "input_tokens": sum(m["input_tokens"] for m in model_calls),
            "output_tokens": sum(m["output_tokens"] for m in model_calls),
            "max_input_tokens": max((m["input_tokens"] for m in model_calls), default=0),
            "model_seconds": round(sum(m["seconds"] for m in model_calls), 1),
            "wall_seconds": round(time.perf_counter() - started, 1),
        },
        "transcript": transcript,
    }
