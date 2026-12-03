"""Ollama backend (https://github.com/ollama/ollama/blob/main/docs/api.md, /api/chat).

Defaults match the project server (scripts/serve_ollama.py): port 11435, flash
attention and 8-bit KV cache, which keeps qwen3:1.7b on a 4 GB GPU at 16k context.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from bankagent.models import Reply, ToolCall

DEFAULT_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435")


class OllamaModel:
    def __init__(
        self,
        model: str = "qwen3:1.7b",
        *,
        url: str = DEFAULT_URL,
        num_ctx: int = 16384,
        temperature: float = 0.0,
        seed: int = 0,
        think: bool = False,
        max_output_tokens: int = 1024,
        timeout: float = 600.0,
    ) -> None:
        self.name = model
        self.url = url.rstrip("/")
        self.options = {
            "num_ctx": num_ctx,
            "temperature": temperature,
            "seed": seed,
            "num_predict": max_output_tokens,
        }
        self.think = think
        self.timeout = timeout
        self._calls = 0

    def describe(self) -> dict[str, Any]:
        return {"backend": "ollama", "model": self.name, "think": self.think, **self.options}

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        body = {
            "model": self.name,
            "messages": [self._to_ollama(m) for m in messages],
            "stream": False,
            "think": self.think,
            "options": self.options,
        }
        if tools:
            body["tools"] = tools
        request = urllib.request.Request(
            f"{self.url}/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read())
        except urllib.error.HTTPError as e:
            # Ollama answers 500 when the model's output can't be parsed as a tool call.
            detail = e.read().decode(errors="replace")
            return Reply(content="", error=f"HTTP {e.code}: {detail}", seconds=time.perf_counter() - start)
        seconds = time.perf_counter() - start

        message = data.get("message", {})
        calls = []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {"__unparsed__": args}
            self._calls += 1
            calls.append(ToolCall(id=raw.get("id") or f"call_{self._calls}", name=fn.get("name", ""), arguments=args))
        return Reply(
            content=message.get("content") or "",
            tool_calls=calls,
            reasoning=message.get("thinking") or "",
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
            seconds=seconds,
        )

    @staticmethod
    def _to_ollama(message: dict) -> dict:
        role = message["role"]
        if role == "tool":
            return {"role": "tool", "content": message["content"], "tool_name": message.get("name", "")}
        out = {"role": role, "content": message.get("content") or ""}
        if message.get("tool_calls"):
            out["tool_calls"] = [
                {"function": {"name": c.name, "arguments": c.arguments}} for c in message["tool_calls"]
            ]
        return out
