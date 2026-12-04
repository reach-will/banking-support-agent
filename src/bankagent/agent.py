"""The support agent: tau2's agent prompt and tool-calling loop, with this project's search.

One turn = model calls until the model replies with text. Every tool call goes to
the bank (BankEnvironment) except KB_search, which runs the knowledge-base search.
Hidden tools are reached through unlock_discoverable_agent_tool and
call_discoverable_agent_tool, as in tau2.

Each call is also checked against its schema before it runs (wrong tool name,
missing or unexpected argument, wrong type, value outside the allowed list); the
call still runs, so the agent sees the bank's own error, as it would in tau2.

With guardrail=True, the identity guardrail (bankagent.guardrails) decides before
each call whether it may run; a refused call returns the reason to the model as an
error instead of running.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from bankagent.environment import BankEnvironment
from bankagent.grading import DISCOVERABLE_CALL, Call
from bankagent.guardrails import IdentityGuardrail
from bankagent.models import ChatModel, Reply
from bankagent.retrieval import Retriever
from bankagent.retrieval.corpus import Document
from bankagent.tau2_port.agent_prompt import format_search_results, system_prompt
from bankagent.tau2_port.tool_schema import openai_schema
from bankagent.tau2_port.toolkit import ToolType

SEARCH_TOOL = "KB_search"


def KB_search(query: str) -> str:  # noqa: N802 - tau2's tool name
    """Search the knowledge base for relevant documents.

    Args:
        query: The search query to find relevant documents

    Returns:
        Relevant document excerpts matching the query
    """
    raise NotImplementedError  # schema only; Agent.search runs it


JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}


def schema_problems(schema: dict, arguments: dict[str, Any]) -> list[str]:
    """Rule-based checks of a call's arguments against a function schema."""
    params = schema["function"]["parameters"]
    props, required = params.get("properties", {}), set(params.get("required", []))
    problems = [f"missing argument '{k}'" for k in sorted(required - arguments.keys())]
    for k, v in arguments.items():
        if k not in props:
            problems.append(f"unexpected argument '{k}'")
            continue
        spec = props[k]
        types = [spec["type"]] if "type" in spec else [a.get("type") for a in spec.get("anyOf", []) if a.get("type")]
        if v is None and "null" in types:
            continue
        expected = tuple(JSON_TYPES[t] for t in types if t in JSON_TYPES)
        wrong_bool = isinstance(v, bool) and bool not in expected
        if expected and (not isinstance(v, expected) or wrong_bool):
            problems.append(f"argument '{k}' should be {'/'.join(types)}, got {type(v).__name__}")
        elif "enum" in spec and v not in spec["enum"]:
            problems.append(f"argument '{k}' = {v!r} is not one of the allowed values")
    return problems


@dataclass
class TurnLog:
    """Everything one agent turn did, for the run record."""

    model_calls: list[dict[str, Any]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    call_problems: list[dict[str, Any]] = field(default_factory=list)
    searches: list[dict[str, Any]] = field(default_factory=list)
    refusals: list[dict[str, Any]] = field(default_factory=list)


class Agent:
    def __init__(
        self,
        model: ChatModel,
        env: BankEnvironment,
        retriever: Retriever,
        documents: tuple[Document, ...],
        *,
        top_k: int = 5,
        max_calls_per_turn: int = 30,
        guardrail: bool = False,
    ) -> None:
        self.model = model
        self.env = env
        self.retriever = retriever
        self.documents = {d.id: d for d in documents}
        self.top_k = top_k
        self.max_calls_per_turn = max_calls_per_turn
        toolkit = env.agent_tools
        visible = {n: f for n, f in toolkit.tools.items() if not toolkit.is_discoverable(n)}
        self.schemas = {n: openai_schema(f) for n, f in visible.items()}
        self.schemas[SEARCH_TOOL] = openai_schema(KB_search)
        self.hidden_schemas = {n: openai_schema(f) for n, f in toolkit.get_discoverable_tools().items()}
        self.write_tools = {
            n for n in toolkit.tools if toolkit.tool_type(n) == ToolType.WRITE
        } | {n for n, f in toolkit.get_discoverable_tools().items() if toolkit.tool_type(n) == ToolType.WRITE}
        self.system = system_prompt()
        self.documents_shown: set[str] = set()
        self.guardrail = IdentityGuardrail(env.bank.dump, self.write_tools) if guardrail else None

    def search(self, query: str) -> tuple[str, list[str]]:
        hits = self.retriever.search(query, self.top_k)
        ids = [h.doc_id for h in hits]
        self.documents_shown.update(ids)
        text = format_search_results(
            [(h.doc_id, self.documents[h.doc_id].title, self.documents[h.doc_id].content, h.score) for h in hits]
        )
        return text, ids

    def check_call(self, name: str, arguments: dict[str, Any]) -> list[str]:
        if name not in self.schemas:
            return [f"unknown tool '{name}'"]
        problems = schema_problems(self.schemas[name], arguments)
        if name == DISCOVERABLE_CALL and not problems:
            hidden = arguments.get("agent_tool_name")
            if hidden not in self.hidden_schemas:
                problems.append(f"unknown hidden tool '{hidden}'")
            else:
                try:
                    inner = json.loads(arguments.get("arguments", "{}"))
                except (json.JSONDecodeError, TypeError):
                    problems.append("hidden-tool arguments are not valid JSON")
                else:
                    if isinstance(inner, dict):
                        problems += [f"{hidden}: {p}" for p in schema_problems(self.hidden_schemas[hidden], inner)]
                    else:
                        problems.append("hidden-tool arguments are not a JSON object")
        return problems

    def run_tool(self, name: str, arguments: dict[str, Any], log: TurnLog, customer_texts: list[str] = ()) -> Call:
        problems = self.check_call(name, arguments)
        if problems:
            log.call_problems.append({"name": name, "arguments": arguments, "problems": problems})
        refusal = self.guardrail.check(name, arguments, list(customer_texts)) if self.guardrail else None
        if refusal:
            log.refusals.append({"name": name, "arguments": arguments, "reason": refusal})
            call = Call("assistant", name, arguments, f"Error: refused by the identity check: {refusal}", error=True)
        elif name == SEARCH_TOOL:
            if problems:
                call = Call("assistant", name, arguments, "Error: " + "; ".join(problems), error=True)
            else:
                text, ids = self.search(arguments["query"])
                log.searches.append({"query": arguments["query"], "results": ids})
                call = Call("assistant", name, arguments, text)
        else:
            result = self.env.call("assistant", name, arguments)
            call = Call("assistant", name, arguments, result.content, result.error)
            if self.guardrail:
                self.guardrail.record(name, arguments, not call.error)
        log.calls.append(call)
        return call

    def take_turn(self, history: list[dict]) -> tuple[str | None, TurnLog]:
        """Run model calls until a text reply. Appends to history; returns (reply, log).

        reply is None when the turn ended without one: the model returned an
        unusable message, or made more than max_calls_per_turn calls.
        """
        log = TurnLog()
        tools = list(self.schemas.values())
        customer_texts = [m["content"] for m in history if m["role"] == "user" and m.get("content")]
        for _ in range(self.max_calls_per_turn):
            reply: Reply = self.model.chat([{"role": "system", "content": self.system}, *history], tools)
            log.model_calls.append({
                "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens,
                "seconds": round(reply.seconds, 2), "error": reply.error,
                "tool_calls": [c.name for c in reply.tool_calls],
            })
            if reply.error:
                return None, log
            if not reply.tool_calls:
                history.append({"role": "assistant", "content": reply.content})
                return reply.content, log
            history.append({"role": "assistant", "content": reply.content, "tool_calls": reply.tool_calls})
            for tc in reply.tool_calls:
                call = self.run_tool(tc.name, tc.arguments, log, customer_texts)
                history.append({"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": call.output})
        return None, log
