"""Run one task through the agent loop against the MCP server.

    africapep-agent "Screen John Mahama from Ghana" --provider heuristic
    africapep-agent "..." --provider anthropic      # needs ANTHROPIC_API_KEY
    africapep-agent "..." --provider openai         # needs OPENAI_MODEL, OPENAI_API_KEY, optional OPENAI_BASE_URL

The server is started as a subprocess over stdio, exactly as Claude Desktop starts it.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from mcp import Client, StdioServerParameters

from africapep_mcp.agent.heuristic import HeuristicModel, NaiveModel
from africapep_mcp.agent.loop import run_agent
from africapep_mcp.agent.models import AnthropicModel, OpenAICompatModel
from africapep_mcp.agent.trace import Tracer


def make_model(provider: str):
    if provider == "anthropic":
        return AnthropicModel()
    if provider == "openai":
        return OpenAICompatModel()
    if provider == "naive":
        return NaiveModel()
    return HeuristicModel()


async def _main(args: argparse.Namespace) -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "africapep_mcp.server"], env=dict(os.environ))
    tracer = Tracer(args.trace)
    async with Client(params) as session:
        result = await run_agent(args.task, make_model(args.provider), session, tracer, max_steps=args.max_steps)
    print(result.final_text or f"(run ended: {result.status})")
    if args.trace:
        print(f"trace: {args.trace}", file=sys.stderr)
    return 0 if result.status == "completed" else 1


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="africapep-agent")
    p.add_argument("task")
    p.add_argument("--provider", choices=["heuristic", "naive", "anthropic", "openai"], default="heuristic")
    p.add_argument("--trace", default="traces/run.jsonl")
    p.add_argument("--max-steps", type=int, default=6)
    raise SystemExit(asyncio.run(_main(p.parse_args(argv))))


if __name__ == "__main__":
    main()
