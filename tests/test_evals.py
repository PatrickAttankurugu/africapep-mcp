import asyncio
import json

from africapep_mcp import evals
from africapep_mcp.evals import arg_matches, score_trace

CASE = {"id": "c", "category": "x",
        "expected_calls": [{"tool": "screen_name", "args": {"name": "Ama Example", "country": "GH"}}],
        "expected_outcome": {"type": "match", "name_contains": ["Example"], "nationality": "GH"}}
RESULT = json.dumps({"matches": [{"matched_name": "Ama Example", "aliases": [], "nationality": "GH", "match_score": 1.0}]})


def events(args, name="screen_name", content=RESULT, is_error=False):
    return [
        {"event": "tool_call", "name": name, "arguments": args},
        {"event": "tool_result", "name": name, "content": content, "is_error": is_error, "latency_ms": 5},
    ]


def test_correct_trace_passes():
    s = score_trace(CASE, events({"name": "ama  example", "country": "gh"}))
    assert s.passed


def test_wrong_country_fails_arguments_only():
    s = score_trace(CASE, events({"name": "Ama Example", "country": "NG"}))
    assert s.tool_selection and not s.arguments


def test_wrong_tool_fails_selection():
    s = score_trace(CASE, events({"query": "Ama"}, name="search_peps"))
    assert not s.tool_selection and not s.arguments


def test_null_expected_means_absent():
    assert arg_matches("country", None, {"name": "x"})
    assert not arg_matches("country", None, {"country": "GH"})


def test_error_result_fails_outcome():
    s = score_trace(CASE, events({"name": "Ama Example", "country": "GH"}, content="boom", is_error=True))
    assert not s.outcome


def test_offline_replay_of_recorded_cases(tmp_path):
    cases = json.loads(evals.CASES.read_text(encoding="utf-8"))
    scores, meta = asyncio.run(evals.run_cases(cases, "heuristic", "replay", tmp_path))
    assert meta["replay_misses"] == []
    assert len(scores) == len(cases) >= 10
    assert all(s.passed for s in scores), [s for s in scores if not s.passed]


def test_naive_control_scores_low(tmp_path):
    cases = json.loads(evals.CASES.read_text(encoding="utf-8"))
    scores, _ = asyncio.run(evals.run_cases(cases, "naive", "replay", tmp_path))
    assert sum(s.arguments for s in scores) == 0
