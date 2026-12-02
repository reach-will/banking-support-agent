"""The bank as an environment: run a tool call for the agent or the customer.

Mirrors tau2's ``Environment.get_response``: the call goes to the agent's or the
customer's toolkit by requestor; an exception becomes ``"Error: <message>"``.
Each call runs in its own storage session, saved when the call ends.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from bankagent.store import Bank
from bankagent.tau2_port.tools import KnowledgeTools, KnowledgeUserTools

Requestor = Literal["assistant", "user"]


@dataclass
class ToolResult:
    content: str
    error: bool


class BankEnvironment:
    def __init__(self, bank: Bank, read_log_allowlist: set[str] | None = None) -> None:
        self.bank = bank
        self.agent_tools = KnowledgeTools(db=None)
        self.agent_tools.set_read_log_allowlist(read_log_allowlist)
        self.user_tools = KnowledgeUserTools(db=None)

    def call(self, requestor: Requestor, name: str, arguments: dict[str, Any]) -> ToolResult:
        toolkit = self.agent_tools if requestor == "assistant" else self.user_tools
        with self.bank.session() as db:
            toolkit.db = db
            try:
                if name not in toolkit.tools:
                    raise ValueError(f"Tool '{name}' not found.")
                result = toolkit.tools[name](**arguments)
            except Exception as e:  # noqa: BLE001 - tau2 turns any exception into text
                return ToolResult(f"Error: {e}", error=True)
            finally:
                toolkit.db = None
        return ToolResult(result if isinstance(result, str) else str(result), error=False)
