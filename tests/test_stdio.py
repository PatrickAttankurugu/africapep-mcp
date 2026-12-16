import os
import sys

from mcp import Client, StdioServerParameters


async def test_server_starts_over_stdio_and_lists_tools():
    env = dict(os.environ, AFRICAPEP_API_URL="http://127.0.0.1:9")  # no network needed to list tools
    params = StdioServerParameters(command=sys.executable, args=["-m", "africapep_mcp.server"], env=env)
    async with Client(params) as c:
        names = sorted(t.name for t in (await c.list_tools()).tools)
        bad = await c.call_tool("screen_name", {"name": "Ama Example"})
    assert names == ["get_profile", "list_countries", "screen_name", "search_peps"]
    assert bad.is_error and "Could not reach" in bad.content[0].text
