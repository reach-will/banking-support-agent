# Ported from tau2-bench (https://github.com/sierra-research/tau2-bench),
# commit eb922f20204e3ed2e639699c87c6844f294d48e2: AGENT_INSTRUCTION and SYSTEM_PROMPT
# from src/tau2/agent/llm_agent.py, the {{component:NAME}} substitution from
# src/tau2/domains/banking_knowledge/retrieval.py, and the KB_search result format
# from src/tau2/domains/banking_knowledge/retrieval_mixins.py.
# Copyright (c) Sierra Research, MIT licence: see data/tau2_banking/LICENSE.
# Changes: the search result drops tau2's timing line; the policy template is
# tau2's classic_rag.md without the grep tool, which this agent does not have.

import re

from bankagent.data import TAU2

AGENT_INSTRUCTION = """
You are a customer service agent that helps the user according to the <policy> provided below.
In each turn you can either:
- Send a message to the user.
- Make a tool call.
You cannot do both at the same time.

Try to be helpful and always follow the policy. Always make sure you generate valid JSON only.
""".strip()

SYSTEM_PROMPT = """
<instructions>
{agent_instruction}
</instructions>
<policy>
{domain_policy}
</policy>
""".strip()

POLICY_TEMPLATE = """{{component:policy_header}}

**Search the knowledge base** for relevant information when appropriate using the provided `KB_search` tool.

{{component:additional_instructions}}"""

GREETING = "Hi! How can I help you today?"


def render_policy(template: str = POLICY_TEMPLATE) -> str:
    components = TAU2 / "prompts" / "components"

    def component(match: re.Match) -> str:
        return (components / f"{match.group(1)}.md").read_text(encoding="utf-8").strip()

    return re.sub(r"\{\{component:(\w+)\}\}", component, template)


def system_prompt() -> str:
    return SYSTEM_PROMPT.format(agent_instruction=AGENT_INSTRUCTION, domain_policy=render_policy())


def format_search_results(hits: list[tuple[str, str, str, float]]) -> str:
    """hits: (doc_id, title, content, score) in rank order."""
    if not hits:
        return "No relevant documents found."
    return "\n".join(
        f"{i}. {title}\n   ID: {doc_id}\n   Score: {score:.4f}\n   Content: {content}\n"
        for i, (doc_id, title, content, score) in enumerate(hits, 1)
    )
