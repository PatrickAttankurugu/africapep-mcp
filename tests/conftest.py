import json

import httpx
import pytest

from africapep_mcp.api import AfricaPEPClient
from africapep_mcp.config import Settings

MATCH = {
    "pep_id": "wd:Q1", "matched_name": "Ama Example", "match_score": 0.93, "match": True,
    "pep_tier": 1, "risk_level": "high", "is_active": True, "nationality": "GH", "flag": "X",
    "date_of_birth": "1960-05-01", "aliases": ["A. Example"] * 8,
    "positions": [{"title": "Minister", "institution": "Ministry", "country": "GH", "flag": "X",
                   "branch": "EXECUTIVE", "start_date": None, "end_date": None, "is_current": True}],
    "sources": [{"source_url": "https://www.wikidata.org/wiki/Q1", "source_type": "WIKIDATA", "country": "GH"}],
    "datasets": ["africapep-wikidata"],
    "explanation": {"name_similarity": 0.93, "best_variant_score": 0.93, "method": "x", "matched_variant": None},
}
PROFILE = {"id": "wd:Q1", "full_name": "Ama Example", "aliases": [], "nationality": "GH", "flag": "X",
           "pep_tier": 1, "risk_level": "high", "is_active_pep": True, "positions": MATCH["positions"],
           "sources": [], "datasets": ["africapep-wikidata"]}


def fake_api_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/v1/screen":
        body = json.loads(request.content)
        matches = [] if "Nobody" in body["name"] else [MATCH]
        return httpx.Response(200, json={"query": body["name"], "threshold": body["threshold"],
                                         "total_matches": len(matches), "matches": matches,
                                         "screening_id": "s1", "screened_at": "2026-01-01T00:00:00Z"})
    if path == "/api/v1/pep/wd:Q1":
        return httpx.Response(200, json=PROFILE)
    if path.startswith("/api/v1/pep/"):
        return httpx.Response(404, json={"detail": "PEP not found"})
    if path == "/api/v1/search":
        return httpx.Response(200, json={"query": request.url.params["q"], "total": 1, "page": 1, "limit": 10,
                                         "results": [{"id": "wd:Q1", "full_name": "Ama Example", "pep_tier": 1,
                                                      "is_active": True, "nationality": "GH", "positions": []}]})
    if path == "/api/v1/countries":
        return httpx.Response(200, json={"total_countries": 1, "countries": [
            {"code": "GH", "name": "Ghana", "flag": "X", "region": "West", "pep_count": 10}]})
    return httpx.Response(404, json={"detail": "Not Found"})


def make_client(handler=fake_api_handler, **settings) -> AfricaPEPClient:
    s = Settings(api_url="https://api.test", **settings)
    return AfricaPEPClient(s, transport=httpx.MockTransport(handler))


@pytest.fixture
def fake_client():
    return make_client()
