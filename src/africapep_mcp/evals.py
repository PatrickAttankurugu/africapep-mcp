"""Tool-call checks: run each case through the agent loop, then score the trace.

    python -m africapep_mcp.evals                       # heuristic model, recorded API responses (offline)
    python -m africapep_mcp.evals --backend live        # heuristic model, live public API
    python -m africapep_mcp.evals --backend live --record   # live, and refresh the recording
    python -m africapep_mcp.evals --provider anthropic  # a real model (paid calls, not run in CI)

Scores come only from the JSONL traces, so a trace from any client can be scored.

Per case:
  tool_selection  the tools called, in order, equal the expected sequence
  arguments       every expected argument matches (names compared case and spacing
                  insensitive, country codes upper-cased, null means "must be absent")
  outcome         the tool result has the expected shape: a match containing a name,
                  no match, several candidates, a date-of-birth verdict, a profile
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from mcp import Client

from africapep_mcp.agent.loop import run_agent
from africapep_mcp.agent.trace import Tracer, read_trace
from africapep_mcp.api import AfricaPEPClient
from africapep_mcp.config import Settings
from africapep_mcp.server import build_server

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "cases.json"
CASSETTE = ROOT / "evals" / "fixtures" / "api_cassette.json"


# ------------------------------------------------------------- recordings

def request_key(request: httpx.Request) -> str:
    query = "&".join(sorted(str(request.url.query, "utf-8").split("&"))) if request.url.query else ""
    body = ""
    if request.content:
        try:
            body = json.dumps(json.loads(request.content), sort_keys=True)
        except ValueError:
            body = request.content.decode("utf-8", "replace")
    return f"{request.method} {request.url.path}?{query} {body}".strip()


class RecordingTransport(httpx.AsyncBaseTransport):
    """Passes requests to the network, keeps every response, and waits between calls."""

    def __init__(self, delay_s: float = 1.0):
        self.inner = httpx.AsyncHTTPTransport()
        self.delay_s = delay_s
        self.recorded: dict[str, dict] = {}
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if self.calls:
            await asyncio.sleep(self.delay_s)
        self.calls += 1
        resp = await self.inner.handle_async_request(request)
        content = await resp.aread()
        try:
            payload = json.loads(content)
        except ValueError:
            payload = content.decode("utf-8", "replace")
        self.recorded[request_key(request)] = {"status": resp.status_code, "json": payload}
        return httpx.Response(resp.status_code, headers=resp.headers, content=content, request=request)


class ReplayTransport(httpx.AsyncBaseTransport):
    """Serves recorded responses. An unrecorded request gets a 404 that says so."""

    def __init__(self, recorded: dict[str, dict]):
        self.recorded = recorded
        self.misses: list[str] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        key = request_key(request)
        hit = self.recorded.get(key)
        if hit is None:
            self.misses.append(key)
            return httpx.Response(404, json={"detail": "not in recording"}, request=request)
        return httpx.Response(hit["status"], json=hit["json"], request=request)


# ---------------------------------------------------------------- scoring

def norm_name(value: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\-']", "", str(value))).strip().casefold()


def arg_matches(key: str, expected: Any, actual_args: dict) -> bool:
    if expected is None:
        return actual_args.get(key) in (None, "")
    if key not in actual_args:
        return False
    actual = actual_args[key]
    if key in ("name", "query"):
        return norm_name(actual) == norm_name(expected)
    if key == "country":
        return str(actual).upper() == str(expected).upper()
    if isinstance(expected, float):
        try:
            return abs(float(actual) - expected) < 1e-6
        except (TypeError, ValueError):
            return False
    return str(actual).strip() == str(expected).strip()


def check_outcome(expected: dict, results: list[dict]) -> tuple[bool, str]:
    ok_results = [r for r in results if not r["is_error"]]
    if not ok_results:
        return False, "no successful tool result"
    payload = json.loads(ok_results[-1]["content"])
    kind = expected["type"]
    if kind in ("match", "no_match", "multiple", "dob_match"):
        screens = [json.loads(r["content"]) for r in ok_results if r["name"] == "screen_name"]
        if not screens:
            return False, "no screen_name result"
        matches = screens[-1].get("matches") or []
        if kind == "no_match":
            return (not matches), f"{len(matches)} match(es)"
        if kind == "multiple":
            return len(matches) >= expected["min"], f"{len(matches)} match(es)"
        if not matches:
            return False, "0 matches"
        top = matches[0]
        if kind == "dob_match":
            return top.get("dob_match") == expected["value"], f"top dob_match={top.get('dob_match')}"
        names = [top["matched_name"], *top.get("aliases", [])]
        name_ok = any(n.casefold() in " ".join(names).casefold() for n in expected["name_contains"])
        nat_ok = "nationality" not in expected or top.get("nationality") == expected["nationality"]
        return name_ok and nat_ok, f"top={top['matched_name']} ({top.get('nationality')}, {top['match_score']})"
    if kind == "profile":
        name = payload.get("full_name") or ""
        ok = "positions" in payload and any(n.casefold() in name.casefold() for n in expected["name_contains"])
        return ok, f"profile={name!r}"
    if kind == "search":
        return len(payload.get("results") or []) >= expected["min"], f"{payload.get('total')} result(s)"
    if kind == "countries":
        return (payload.get("total_countries") or 0) >= expected["min"], f"{payload.get('total_countries')} countries"
    return False, f"unknown outcome type {kind}"


@dataclass
class CaseScore:
    case_id: str
    category: str
    tool_selection: bool
    arguments: bool
    outcome: bool
    detail: str
    tool_latency_ms: float

    @property
    def passed(self) -> bool:
        return self.tool_selection and self.arguments and self.outcome


def score_trace(case: dict, events: list[dict]) -> CaseScore:
    calls = [e for e in events if e["event"] == "tool_call"]
    results = [e for e in events if e["event"] == "tool_result"]
    expected = case["expected_calls"]
    selection = [c["name"] for c in calls] == [e["tool"] for e in expected]
    args_ok = selection and all(
        arg_matches(k, v, call["arguments"])
        for exp, call in zip(expected, calls)
        for k, v in exp["args"].items()
    )
    outcome_ok, detail = check_outcome(case["expected_outcome"], results)
    latency = sum(r.get("latency_ms", 0) for r in results)
    if not selection:
        detail = f"called {[c['name'] for c in calls]}; " + detail
    elif not args_ok:
        detail = f"args {[c['arguments'] for c in calls]}; " + detail
    return CaseScore(case["id"], case["category"], selection, args_ok, outcome_ok, detail, round(latency, 1))


# ---------------------------------------------------------------- running

def make_model(provider: str):
    from africapep_mcp.agent.cli import make_model as _make
    return _make(provider)


async def run_cases(cases: list[dict], provider: str, backend: str, trace_dir: Path,
                    record: bool = False, delay_s: float = 1.0) -> tuple[list[CaseScore], dict]:
    settings = Settings.from_env()
    meta: dict[str, Any] = {"backend": backend, "provider": provider, "api_url": settings.api_url}
    if backend == "live":
        transport: httpx.AsyncBaseTransport = RecordingTransport(delay_s=delay_s)
    else:
        transport = ReplayTransport(json.loads(CASSETTE.read_text(encoding="utf-8")))
    api = AfricaPEPClient(settings, transport=transport)
    server = build_server(api)
    model = make_model(provider)
    scores = []
    trace_dir.mkdir(parents=True, exist_ok=True)
    async with Client(server) as session:
        for case in cases:
            path = trace_dir / f"{case['id']}.jsonl"
            tracer = Tracer(path, run_id=case["id"])
            await run_agent(case["task"], model, session, tracer)
            scores.append(score_trace(case, read_trace(path)))
    await api.aclose()
    if isinstance(transport, RecordingTransport):
        meta["api_calls"] = transport.calls
        if record:
            CASSETTE.parent.mkdir(parents=True, exist_ok=True)
            CASSETTE.write_text(json.dumps(transport.recorded, indent=1, ensure_ascii=False, sort_keys=True),
                                encoding="utf-8")
    else:
        meta["replay_misses"] = transport.misses
    return scores, meta


def render_table(scores: list[CaseScore], meta: dict) -> str:
    def mark(b: bool) -> str:
        return "pass" if b else "FAIL"
    n = len(scores)
    lines = [
        f"Backend: {meta['backend']}. Model: {meta['provider']}. Cases: {n}.",
        "",
        "| Case | Category | Tool selection | Arguments | Outcome | Detail |",
        "|---|---|---|---|---|---|",
    ]
    for s in scores:
        lines.append(f"| {s.case_id} | {s.category} | {mark(s.tool_selection)} | {mark(s.arguments)} | "
                     f"{mark(s.outcome)} | {s.detail.replace('|', '/')} |")
    lines += [
        "",
        f"Tool selection: {sum(s.tool_selection for s in scores)}/{n}. "
        f"Arguments: {sum(s.arguments for s in scores)}/{n}. "
        f"Outcome: {sum(s.outcome for s in scores)}/{n}. "
        f"All three: {sum(s.passed for s in scores)}/{n}.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m africapep_mcp.evals")
    p.add_argument("--provider", choices=["heuristic", "naive", "anthropic", "openai"], default="heuristic")
    p.add_argument("--backend", choices=["replay", "live"], default="replay")
    p.add_argument("--record", action="store_true", help="with --backend live, overwrite the recording")
    p.add_argument("--delay", type=float, default=1.0, help="seconds between live API calls")
    p.add_argument("--only", nargs="*", help="case ids to run")
    p.add_argument("--out", default=str(ROOT / "evals" / "results"))
    args = p.parse_args(argv)

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in set(args.only)]
    out = Path(args.out)
    started = time.time()
    scores, meta = asyncio.run(run_cases(cases, args.provider, args.backend,
                                         out / f"traces-{args.backend}-{args.provider}", args.record, args.delay))
    table = render_table(scores, meta)
    meta["elapsed_s"] = round(time.time() - started, 1)
    (out / f"{args.backend}-{args.provider}.md").write_text(table + "\n", encoding="utf-8")
    (out / f"{args.backend}-{args.provider}.json").write_text(
        json.dumps({"meta": meta, "scores": [s.__dict__ | {"passed": s.passed} for s in scores]}, indent=1),
        encoding="utf-8")
    print(table)
    print(json.dumps(meta))
    if meta.get("replay_misses"):
        print("Requests missing from the recording:", *meta["replay_misses"], sep="\n  ")


if __name__ == "__main__":
    main()
