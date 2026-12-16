import httpx
import pytest

from africapep_mcp.api import APIError
from tests.conftest import make_client


async def test_screen_sends_only_given_fields():
    seen = {}

    def handler(request):
        seen["body"] = request.content
        seen["headers"] = request.headers
        return httpx.Response(200, json={"matches": []})

    client = make_client(handler, api_key="k123")
    await client.screen("Ama Example", country="GH")
    assert b'"country":"GH"' in seen["body"].replace(b" ", b"")
    assert b"date_of_birth" not in seen["body"]
    assert seen["headers"]["X-API-Key"] == "k123"
    assert seen["headers"]["User-Agent"].startswith("africapep-mcp/")


async def test_no_api_key_header_by_default():
    seen = {}

    def handler(request):
        seen["headers"] = request.headers
        return httpx.Response(200, json={})

    await make_client(handler).countries()
    assert "X-API-Key" not in seen["headers"]


async def test_404_is_not_found():
    client = make_client(lambda r: httpx.Response(404, json={"detail": "PEP not found"}))
    with pytest.raises(APIError) as err:
        await client.get_profile("wd:Q9")
    assert err.value.kind == "not_found"


async def test_429_is_retried_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"detail": "slow down"})
        return httpx.Response(200, json={"ok": True})

    assert await make_client(handler, max_retries=1).countries() == {"ok": True}
    assert len(calls) == 2


async def test_rate_limit_after_retries_gives_readable_error():
    client = make_client(lambda r: httpx.Response(429, headers={"Retry-After": "0"}), max_retries=1)
    with pytest.raises(APIError) as err:
        await client.countries()
    assert err.value.kind == "rate_limited"
    assert "rate limit" in str(err.value)


async def test_503_exhausts_retries():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503, headers={"Retry-After": "0"}, json={"detail": "db down"})

    with pytest.raises(APIError) as err:
        await make_client(handler, max_retries=2).countries()
    assert err.value.kind == "server_error"
    assert len(calls) == 3


async def test_timeout(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(APIError) as err:
        await make_client(handler, max_retries=0, timeout_s=3).countries()
    assert err.value.kind == "timeout"
    assert "3 seconds" in str(err.value)


async def test_connection_error():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(APIError) as err:
        await make_client(handler, max_retries=0).countries()
    assert err.value.kind == "unreachable"


async def test_422_detail_list_is_flattened():
    client = make_client(lambda r: httpx.Response(422, json={"detail": [{"msg": "name too short"}]}))
    with pytest.raises(APIError) as err:
        await client.screen("A")
    assert err.value.kind == "invalid_input"
    assert "name too short" in str(err.value)


async def test_non_json_body():
    client = make_client(lambda r: httpx.Response(200, text="<html>"))
    with pytest.raises(APIError) as err:
        await client.countries()
    assert err.value.kind == "bad_response"


async def test_401_mentions_api_key():
    client = make_client(lambda r: httpx.Response(401, json={"detail": "no"}))
    with pytest.raises(APIError) as err:
        await client.health()
    assert "AFRICAPEP_API_KEY" in str(err.value)
