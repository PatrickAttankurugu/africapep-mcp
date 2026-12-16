"""Model adapters behind one small interface.

The loop speaks a neutral message format:

    {"role": "user", "content": str}
    {"role": "assistant", "text": str, "tool_calls": [ToolCall], "raw": provider payload}
    {"role": "tool", "results": [{"id", "name", "content", "is_error"}]}

Each adapter converts that to its provider's wire format. ``raw`` keeps the
provider's own assistant content so it can be sent back unchanged (Claude
needs its thinking blocks returned as they came).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelTurn:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"
    usage: dict[str, Any] = field(default_factory=dict)
    raw: Any = None


class Model(Protocol):
    name: str

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn: ...


class ModelError(Exception):
    pass


# ---------------------------------------------------------------- Anthropic

class AnthropicModel:
    """Claude through the official ``anthropic`` SDK (install the ``anthropic`` extra)."""

    def __init__(self, model: str | None = None, max_tokens: int = 16000, effort: str = "medium"):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise ModelError("Install the anthropic extra: pip install 'africapep-mcp[anthropic]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.AsyncAnthropic()
        self.name = model or os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
        self.max_tokens = max_tokens
        self.effort = effort

    @staticmethod
    def to_wire(messages: list[dict]) -> list[dict]:
        wire: list[dict] = []
        for m in messages:
            if m["role"] == "user":
                wire.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                if m.get("raw") is not None:
                    content = m["raw"]
                else:
                    content = ([{"type": "text", "text": m["text"]}] if m.get("text") else []) + [
                        {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                        for c in m.get("tool_calls", [])
                    ]
                wire.append({"role": "assistant", "content": content})
            elif m["role"] == "tool":
                wire.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"],
                     "is_error": bool(r.get("is_error"))}
                    for r in m["results"]
                ]})
        return wire

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn:
        try:
            resp = await self.client.messages.create(
                model=self.name,
                max_tokens=self.max_tokens,
                system=system,
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                tools=[{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools],
                messages=self.to_wire(messages),
            )
        except self._anthropic.RateLimitError as exc:
            raise ModelError(f"Anthropic rate limit: {exc}") from exc
        except self._anthropic.APIStatusError as exc:
            raise ModelError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        except self._anthropic.APIConnectionError as exc:
            raise ModelError(f"Could not reach the Anthropic API: {exc}") from exc
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in resp.content if b.type == "tool_use"]
        return ModelTurn(
            text=text,
            tool_calls=calls,
            stop_reason=resp.stop_reason or "end_turn",
            usage={"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens},
            raw=[b.model_dump(exclude_none=True) for b in resp.content],
        )


# ---------------------------------------------------------- OpenAI-compatible

class OpenAICompatModel:
    """Any server with an OpenAI-style /chat/completions endpoint (OpenAI, Groq, vLLM, Ollama, OpenRouter)."""

    def __init__(self, model: str | None = None, base_url: str | None = None, api_key: str | None = None,
                 timeout_s: float = 120.0):
        self.name = model or os.environ.get("OPENAI_MODEL", "")
        if not self.name:
            raise ModelError("Set OPENAI_MODEL to the model name your endpoint serves.")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.http = httpx.AsyncClient(timeout=timeout_s, headers={"Authorization": f"Bearer {key}"} if key else {})

    @staticmethod
    def to_wire(system: str, messages: list[dict]) -> list[dict]:
        wire: list[dict] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                wire.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                msg: dict[str, Any] = {"role": "assistant", "content": m.get("text") or None}
                if m.get("tool_calls"):
                    msg["tool_calls"] = [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.name, "arguments": json.dumps(c.arguments)}}
                        for c in m["tool_calls"]
                    ]
                wire.append(msg)
            elif m["role"] == "tool":
                for r in m["results"]:
                    wire.append({"role": "tool", "tool_call_id": r["id"], "content": r["content"]})
        return wire

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn:
        body = {
            "model": self.name,
            "messages": self.to_wire(system, messages),
            "tools": [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                        "parameters": t.input_schema}} for t in tools],
        }
        try:
            resp = await self.http.post(f"{self.base_url}/chat/completions", json=body)
        except httpx.HTTPError as exc:
            raise ModelError(f"Could not reach {self.base_url}: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise ModelError(f"Model endpoint returned HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        choice = data["choices"][0]
        msg = choice["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_unparsed": c["function"].get("arguments")}
            calls.append(ToolCall(c["id"], c["function"]["name"], args))
        return ModelTurn(text=msg.get("content") or "", tool_calls=calls,
                         stop_reason=choice.get("finish_reason") or "stop", usage=data.get("usage") or {})


# ----------------------------------------------------------------- Scripted

class ScriptedModel:
    """Replays a fixed list of turns. For unit tests of the loop."""

    name = "scripted"

    def __init__(self, turns: list[ModelTurn]):
        self.turns = list(turns)
        self.seen: list[list[dict]] = []

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn:
        self.seen.append(list(messages))
        if not self.turns:
            return ModelTurn(text="(script exhausted)")
        return self.turns.pop(0)
