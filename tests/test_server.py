import json

import httpx
from mcp import Client

from africapep_mcp.server import build_server
from tests.conftest import make_client


def payload(result):
    return json.loads(result.content[0].text)


async def test_lists_four_read_only_tools(fake_client):
    async with Client(build_server(fake_client)) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == {"screen_name", "get_profile", "search_peps", "list_countries"}
    for t in tools.values():
        assert t.description
        assert t.annotations.read_only_hint is True
    assert tools["screen_name"].input_schema["required"] == ["name"]


async def test_screen_name_shapes_result(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "Ama Example", "country": "gh"})
    assert not r.is_error
    data = payload(r)
    top = data["matches"][0]
    assert top["pep_id"] == "wd:Q1"
    assert "flag" not in top
    assert len(top["aliases"]) == 5
    assert "not a finding" in data["note"]
    assert "dob_match" not in top


async def test_screen_name_dob_fallback(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "Ama Example", "date_of_birth": "1971"})
    top = payload(r)["matches"][0]
    assert top["dob_match"] == "mismatch"
    assert top["dob_match_source"] == "mcp_server"


async def test_screen_name_no_match(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "Nobody Here"})
    assert payload(r)["matches"] == []


async def test_bad_country_is_tool_error(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "Ama Example", "country": "Ghana"})
    assert r.is_error
    assert "alpha-2" in r.content[0].text


async def test_bad_dob_is_tool_error(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "Ama Example", "date_of_birth": "01/02/1960"})
    assert r.is_error


async def test_schema_rejects_short_name(fake_client):
    async with Client(build_server(fake_client)) as c:
        r = await c.call_tool("screen_name", {"name": "A"})
    assert r.is_error


async def test_get_profile_found_and_missing(fake_client):
    async with Client(build_server(fake_client)) as c:
        ok = await c.call_tool("get_profile", {"pep_id": "wd:Q1"})
        missing = await c.call_tool("get_profile", {"pep_id": "wd:Q999"})
        bad = await c.call_tool("get_profile", {"pep_id": "../etc/passwd"})
    assert payload(ok)["full_name"] == "Ama Example"
    assert missing.is_error and "No AfricaPEP profile" in missing.content[0].text
    assert bad.is_error and "malformed" in bad.content[0].text


async def test_search_and_countries(fake_client):
    async with Client(build_server(fake_client)) as c:
        s = await c.call_tool("search_peps", {"query": "Example", "country": "GH"})
        k = await c.call_tool("list_countries", {})
    assert payload(s)["results"][0]["pep_id"] == "wd:Q1"
    assert payload(k)["countries"][0] == {"code": "GH", "name": "Ghana", "region": "West", "pep_count": 10}


async def test_api_down_is_reported_to_model():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    async with Client(build_server(make_client(handler, max_retries=0))) as c:
        r = await c.call_tool("screen_name", {"name": "Ama Example"})
    assert r.is_error
    assert "Could not reach the AfricaPEP API" in r.content[0].text
