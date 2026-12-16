"""The agent loop: model proposes tool calls, MCP executes them, repeat.

No framework. The loop is about sixty lines and every step is traced.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from africapep_mcp.agent.models import Model, ModelError, ToolCall, ToolSpec
from africapep_mcp.agent.trace import Stopwatch, Tracer

SYSTEM_PROMPT = """You help compliance analysts screen people against AfricaPEP, an open dataset of \
politically exposed persons (PEPs) in Africa, using the tools provided.

- To check a person, call screen_name with the person's name (no titles such as President or Dr). \
Pass country as an ISO 3166-1 alpha-2 code when the request names a country, and date_of_birth when given.
- Call get_profile only when the request asks for the full record or details of a match.
- Use search_peps for keyword browsing and list_countries for coverage questions.
- Report what the tools returned. A match is a lead for review, never a verdict, and an empty \
result does not prove someone is not a PEP. Do not guess facts that are not in the tool results."""


@dataclass
class AgentResult:
    final_text: str
    status: str
    steps: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _result_text(result: Any) -> str:
    if getattr(result, "structured_content", None) is not None:
        return json.dumps(result.structured_content, ensure_ascii=False)
    parts = [getattr(c, "text", "") for c in result.content or []]
    return "\n".join(p for p in parts if p)


async def run_agent(task: str, model: Model, session: Any, tracer: Tracer | None = None,
                    max_steps: int = 6, system: str = SYSTEM_PROMPT) -> AgentResult:
    """Run one task. ``session`` is a connected ``mcp.Client`` (stdio, HTTP or in-process)."""
    tracer = tracer or Tracer()
    listed = await session.list_tools()
    tools = [ToolSpec(t.name, t.description or "", t.input_schema) for t in listed.tools]
    tracer.log("run_start", task=task, model=model.name, tools=[t.name for t in tools], max_steps=max_steps)

    messages: list[dict] = [{"role": "user", "content": task}]
    calls_made: list[dict[str, Any]] = []
    for step in range(1, max_steps + 1):
        tracer.log("model_request", step=step, n_messages=len(messages))
        try:
            with Stopwatch() as sw:
                turn = await model.complete(system, messages, tools)
        except ModelError as exc:
            tracer.log("model_error", step=step, error=str(exc), latency_ms=sw.ms)
            tracer.log("run_end", status="model_error", steps=step, final_text="")
            return AgentResult("", "model_error", step, calls_made)
        tracer.log("model_response", step=step, text=turn.text, stop_reason=turn.stop_reason,
                   tool_calls=[{"id": c.id, "name": c.name, "arguments": c.arguments} for c in turn.tool_calls],
                   usage=turn.usage, latency_ms=sw.ms)
        messages.append({"role": "assistant", "text": turn.text, "tool_calls": turn.tool_calls, "raw": turn.raw})

        if not turn.tool_calls:
            status = "refusal" if turn.stop_reason == "refusal" else "completed"
            tracer.log("run_end", status=status, steps=step, final_text=turn.text)
            return AgentResult(turn.text, status, step, calls_made)

        results = []
        for call in turn.tool_calls:
            results.append(await _execute(session, call, step, tracer, calls_made))
        messages.append({"role": "tool", "results": results})

    tracer.log("run_end", status="max_steps", steps=max_steps, final_text="")
    return AgentResult("", "max_steps", max_steps, calls_made)


async def _execute(session: Any, call: ToolCall, step: int, tracer: Tracer, calls_made: list) -> dict:
    tracer.log("tool_call", step=step, call_id=call.id, name=call.name, arguments=call.arguments)
    with Stopwatch() as sw:
        try:
            result = await session.call_tool(call.name, call.arguments)
            text, is_error = _result_text(result), bool(result.is_error)
        except Exception as exc:  # transport failure: report it to the model, keep the run alive
            text, is_error = f"Tool transport error: {type(exc).__name__}: {exc}", True
    tracer.log("tool_result", step=step, call_id=call.id, name=call.name, is_error=is_error,
               content=text, latency_ms=sw.ms)
    calls_made.append({"name": call.name, "arguments": call.arguments, "is_error": is_error})
    return {"id": call.id, "name": call.name, "content": text, "is_error": is_error}
