import json

import httpx

from africapep_mcp.agent.models import AnthropicModel, OpenAICompatModel, ToolCall, ToolSpec

MESSAGES = [
    {"role": "user", "content": "Screen Ama"},
    {"role": "assistant", "text": "Checking.", "tool_calls": [ToolCall("t1", "screen_name", {"name": "Ama"})], "raw": None},
    {"role": "tool", "results": [{"id": "t1", "name": "screen_name", "content": "{}", "is_error": False}]},
]


def test_anthropic_wire_format():
    wire = AnthropicModel.to_wire(MESSAGES)
    assert wire[1]["content"][1] == {"type": "tool_use", "id": "t1", "name": "screen_name", "input": {"name": "Ama"}}
    assert wire[2] == {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": "{}", "is_error": False}]}


def test_anthropic_raw_content_is_sent_back_unchanged():
    raw = [{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "tool_use", "id": "t1", "name": "x", "input": {}}]
    wire = AnthropicModel.to_wire([{"role": "assistant", "text": "", "tool_calls": [], "raw": raw}])
    assert wire[0]["content"] is raw


def test_openai_wire_format():
    wire = OpenAICompatModel.to_wire("sys", MESSAGES)
    assert wire[0] == {"role": "system", "content": "sys"}
    assert json.loads(wire[2]["tool_calls"][0]["function"]["arguments"]) == {"name": "Ama"}
    assert wire[3] == {"role": "tool", "tool_call_id": "t1", "content": "{}"}


async def test_openai_parses_tool_calls(monkeypatch):
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"finish_reason": "tool_calls", "message": {
            "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {
                "name": "screen_name", "arguments": "{\"name\": \"Ama\", \"country\": \"GH\"}"}}]}}],
            "usage": {"prompt_tokens": 5}})

    model = OpenAICompatModel(model="test-model", base_url="https://llm.test/v1", api_key="k")
    model.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    turn = await model.complete("sys", [{"role": "user", "content": "hi"}],
                                [ToolSpec("screen_name", "d", {"type": "object"})])
    assert turn.tool_calls[0].arguments == {"name": "Ama", "country": "GH"}
    assert seen["body"]["tools"][0]["function"]["name"] == "screen_name"
    assert seen["body"]["model"] == "test-model"
