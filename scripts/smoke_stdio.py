"""Client-side smoke test: start the server over stdio with the official MCP client,
list its tools and screen one name against the configured AfricaPEP API.

    python scripts/smoke_stdio.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "africapep_mcp.server"], env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"server: {init.server_info.name} {init.server_info.version}, protocol {init.protocol_version}")
            tools = await session.list_tools()
            print("tools:", ", ".join(t.name for t in tools.tools))
            t0 = time.perf_counter()
            result = await session.call_tool("screen_name", {"name": "Paul Kagame", "country": "RW"})
            ms = (time.perf_counter() - t0) * 1000
            text = "\n".join(getattr(c, "text", "") for c in result.content)
            payload = json.loads(text)
            matches = payload.get("matches") or []
            print(f"screen_name: is_error={result.is_error}, {len(matches)} match(es), {ms:.0f} ms")
            if matches:
                top = matches[0]
                print(f"top: {top.get('pep_id')} {top.get('matched_name')} ({top.get('nationality')}), "
                      f"score {top.get('match_score')}, tier {top.get('pep_tier')}")
            return 0 if (not result.is_error and matches) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
