import json

from mcp import Client

from africapep_mcp.agent.loop import run_agent
from africapep_mcp.agent.models import ModelError, ModelTurn, ScriptedModel, ToolCall
from africapep_mcp.agent.trace import Tracer, read_trace
from africapep_mcp.server import build_server


async def test_tool_call_then_answer(fake_client, tmp_path):
    model = ScriptedModel([
        ModelTurn(tool_calls=[ToolCall("t1", "screen_name", {"name": "Ama Example", "country": "GH"})],
                  stop_reason="tool_use"),
        ModelTurn(text="One candidate."),
    ])
    path = tmp_path / "run.jsonl"
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("Screen Ama Example", model, session, Tracer(path))
    assert result.status == "completed"
    assert result.final_text == "One candidate."
    events = read_trace(path)
    assert [e["event"] for e in events] == [
        "run_start", "model_request", "model_response", "tool_call", "tool_result",
        "model_request", "model_response", "run_end"]
    assert [e["seq"] for e in events] == list(range(1, 9))
    tool_result = events[4]
    assert tool_result["is_error"] is False
    assert json.loads(tool_result["content"])["matches"][0]["pep_id"] == "wd:Q1"
    assert tool_result["latency_ms"] >= 0
    assert events[2]["latency_ms"] >= 0
    # the second model call saw the tool result
    assert model.seen[1][-1]["role"] == "tool"


async def test_tool_error_goes_back_to_model(fake_client):
    model = ScriptedModel([
        ModelTurn(tool_calls=[ToolCall("t1", "get_profile", {"pep_id": "wd:Q404"})]),
        ModelTurn(text="Not found."),
    ])
    tracer = Tracer()
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", model, session, tracer)
    assert result.tool_calls[0]["is_error"] is True
    assert model.seen[1][-1]["results"][0]["is_error"] is True


async def test_unknown_tool_is_error_not_crash(fake_client):
    model = ScriptedModel([ModelTurn(tool_calls=[ToolCall("t1", "delete_everything", {})]), ModelTurn(text="ok")])
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", model, session)
    assert result.status == "completed"
    assert result.tool_calls[0]["is_error"] is True


async def test_parallel_calls_in_one_turn(fake_client):
    model = ScriptedModel([
        ModelTurn(tool_calls=[ToolCall("a", "list_countries", {}), ToolCall("b", "get_profile", {"pep_id": "wd:Q1"})]),
        ModelTurn(text="done"),
    ])
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", model, session)
    assert [c["name"] for c in result.tool_calls] == ["list_countries", "get_profile"]
    assert len(model.seen[1][-1]["results"]) == 2


async def test_max_steps(fake_client):
    loop_turn = ModelTurn(tool_calls=[ToolCall("t", "list_countries", {})])
    model = ScriptedModel([loop_turn] * 10)
    tracer = Tracer()
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", model, session, tracer, max_steps=3)
    assert result.status == "max_steps"
    assert len(result.tool_calls) == 3
    assert tracer.events[-1]["status"] == "max_steps"


async def test_model_error_is_traced(fake_client):
    class Broken:
        name = "broken"

        async def complete(self, *a):
            raise ModelError("endpoint down")

    tracer = Tracer()
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", Broken(), session, tracer)
    assert result.status == "model_error"
    assert any(e["event"] == "model_error" and "endpoint down" in e["error"] for e in tracer.events)


async def test_refusal_status(fake_client):
    model = ScriptedModel([ModelTurn(text="", stop_reason="refusal")])
    async with Client(build_server(fake_client)) as session:
        result = await run_agent("x", model, session)
    assert result.status == "refusal"
