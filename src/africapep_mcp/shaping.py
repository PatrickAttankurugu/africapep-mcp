"""Turn raw API payloads into compact, model-friendly results.

The API returns flag emojis, repeated fields and long alias lists. Agents
read every token, so results are trimmed to what a screening decision needs.
"""

from __future__ import annotations

import re
from typing import Any

RESPONSIBLE_USE = (
    "A match is a lead for review, not a finding. Confirm identity with other data "
    "(date of birth, nationality, role) before acting on it."
)
MAX_ALIASES = 5
MAX_POSITIONS = 5
_DOB_RE = re.compile(r"^(\d{4})(?:-(\d{2})-(\d{2}))?$")


def compare_dob(query: str | None, stored: str | None) -> str | None:
    """Same rules as AfricaPEP's own ``compare_dob``: exact, year, mismatch or unknown.

    A shared year is never a mismatch, because Wikidata often stores a
    year-only birth date as 1 January. Used when the API deployment is older
    than the release that reports ``dob_match`` itself.
    """
    if not query:
        return None
    if not stored:
        return "unknown"
    q, s = _DOB_RE.match(query.strip()), _DOB_RE.match(str(stored)[:10])
    if not q or not s:
        return "unknown"
    if q.group(1) != s.group(1):
        return "mismatch"
    if q.group(2) and q.group(0) == s.group(0):
        return "exact"
    return "year"


def _position(p: dict) -> dict:
    out = {"title": p.get("title", ""), "institution": p.get("institution", ""), "country": p.get("country", "")}
    for key in ("start_date", "end_date"):
        if p.get(key):
            out[key] = p[key]
    if "is_current" in p:
        out["is_current"] = p["is_current"]
    return out


def _sources(items: list[dict] | None) -> list[dict]:
    return [
        {k: s[k] for k in ("source_url", "source_type", "scraped_at") if s.get(k)}
        for s in (items or [])
    ]


def shape_match(m: dict, query_dob: str | None = None) -> dict:
    expl = m.get("explanation") or {}
    out: dict[str, Any] = {
        "pep_id": m.get("pep_id"),
        "matched_name": m.get("matched_name"),
        "match_score": m.get("match_score"),
        "pep_tier": m.get("pep_tier"),
        "risk_level": m.get("risk_level"),
        "is_active": m.get("is_active"),
        "nationality": m.get("nationality", ""),
        "date_of_birth": m.get("date_of_birth"),
        "aliases": (m.get("aliases") or [])[:MAX_ALIASES],
        "positions": [_position(p) for p in (m.get("positions") or [])[:MAX_POSITIONS]],
        "sources": _sources(m.get("sources")),
        "datasets": m.get("datasets") or [],
    }
    if expl.get("matched_variant"):
        out["matched_variant"] = expl["matched_variant"]
    if expl.get("dob_match"):
        out["dob_match"] = expl["dob_match"]
    elif query_dob:
        out["dob_match"] = compare_dob(query_dob, m.get("date_of_birth"))
        out["dob_match_source"] = "mcp_server"
    return out


def shape_screening(raw: dict, max_results: int, query_dob: str | None = None) -> dict:
    matches = raw.get("matches") or []
    return {
        "query": raw.get("query"),
        "threshold": raw.get("threshold"),
        "total_matches": raw.get("total_matches", len(matches)),
        "returned": min(len(matches), max_results),
        "matches": [shape_match(m, query_dob) for m in matches[:max_results]],
        "screening_id": raw.get("screening_id"),
        "screened_at": raw.get("screened_at"),
        "note": RESPONSIBLE_USE,
    }


def shape_profile(raw: dict) -> dict:
    return {
        "pep_id": raw.get("id"),
        "full_name": raw.get("full_name"),
        "aliases": raw.get("aliases") or [],
        "date_of_birth": raw.get("date_of_birth"),
        "nationality": raw.get("nationality", ""),
        "gender": raw.get("gender") or None,
        "pep_tier": raw.get("pep_tier"),
        "risk_level": raw.get("risk_level"),
        "is_active_pep": raw.get("is_active_pep"),
        "positions": [_position(p) for p in raw.get("positions") or []],
        "sources": _sources(raw.get("sources")),
        "datasets": raw.get("datasets") or [],
        "first_seen": raw.get("first_seen"),
        "last_seen": raw.get("last_seen"),
        "note": RESPONSIBLE_USE,
    }


def shape_search(raw: dict) -> dict:
    return {
        "query": raw.get("query"),
        "total": raw.get("total"),
        "results": [
            {
                "pep_id": r.get("id"),
                "full_name": r.get("full_name"),
                "pep_tier": r.get("pep_tier"),
                "is_active": r.get("is_active"),
                "nationality": r.get("nationality", ""),
                "positions": [_position(p) for p in (r.get("positions") or [])[:3]],
            }
            for r in raw.get("results") or []
        ],
    }


def shape_countries(raw: dict) -> dict:
    countries = [
        {"code": c.get("code"), "name": c.get("name"), "region": c.get("region"), "pep_count": c.get("pep_count")}
        for c in raw.get("countries") or []
    ]
    return {"total_countries": raw.get("total_countries", len(countries)), "countries": countries}
