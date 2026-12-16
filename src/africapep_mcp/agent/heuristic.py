"""A deterministic, rule-based stand-in for an LLM.

It reads the task with regular expressions and decides which tool to call,
the way a model would through tool calling. It exists so the loop, the
trace and the evaluator can be exercised without paid API calls. Its scores
measure this harness, not the quality of any language model.
"""

from __future__ import annotations

import json
import re

from africapep_mcp.agent.models import ModelTurn, ToolCall, ToolSpec

COUNTRIES = {
    "algeria": "DZ", "angola": "AO", "benin": "BJ", "botswana": "BW", "burkina faso": "BF",
    "burundi": "BI", "cabo verde": "CV", "cape verde": "CV", "cameroon": "CM",
    "central african republic": "CF", "chad": "TD", "comoros": "KM",
    "democratic republic of the congo": "CD", "dr congo": "CD", "drc": "CD",
    "republic of the congo": "CG", "congo": "CG", "cote d'ivoire": "CI", "côte d'ivoire": "CI",
    "ivory coast": "CI", "djibouti": "DJ", "egypt": "EG", "equatorial guinea": "GQ", "eritrea": "ER",
    "eswatini": "SZ", "swaziland": "SZ", "ethiopia": "ET", "gabon": "GA", "gambia": "GM",
    "the gambia": "GM", "ghana": "GH", "guinea-bissau": "GW", "guinea": "GN", "kenya": "KE",
    "lesotho": "LS", "liberia": "LR", "libya": "LY", "madagascar": "MG", "malawi": "MW", "mali": "ML",
    "mauritania": "MR", "mauritius": "MU", "morocco": "MA", "mozambique": "MZ", "namibia": "NA",
    "niger": "NE", "nigeria": "NG", "rwanda": "RW", "sao tome and principe": "ST", "senegal": "SN",
    "seychelles": "SC", "sierra leone": "SL", "somalia": "SO", "south africa": "ZA",
    "south sudan": "SS", "sudan": "SD", "tanzania": "TZ", "togo": "TG", "tunisia": "TN",
    "uganda": "UG", "zambia": "ZM", "zimbabwe": "ZW",
}
TITLES = r"(?:president|vice[- ]president|former president|dr\.?|hon\.?|honourable|mr\.?|mrs\.?|ms\.?|prof\.?|chief|general|gen\.?|sir|minister)"
ID_RE = re.compile(r"\b(wd:Q\d+)\b")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
YEAR_RE = re.compile(r"\bborn (?:in )?(\d{4})\b", re.I)
THRESHOLD_RE = re.compile(r"threshold (?:of )?(0?\.\d+|1\.0)", re.I)
STOP_WORDS = re.compile(
    r"\s*(?:,|\(|\bfrom\b|\bof\b|\bin\b|\bborn\b|\bwith\b|\band\b|\bwho\b|\bagainst\b|\.$|$)", re.I)


def find_country(text: str) -> str | None:
    m = re.search(r"\(([A-Z]{2})\)", text)
    if m:
        return m.group(1)
    low = text.lower()
    for name in sorted(COUNTRIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", low):
            return COUNTRIES[name]
    return None


def find_name(text: str) -> str | None:
    quoted = re.search(r"[\"“']([^\"”']{2,80})[\"”']", text)
    if quoted:
        name = quoted.group(1)
    else:
        m = re.search(r"\b(?:screen|check|vet)\s+(.+)", text, re.I)
        if not m:
            return None
        rest = m.group(1)
        cut = STOP_WORDS.search(rest)
        name = rest[: cut.start()] if cut else rest
    name = re.sub(rf"^(?:{TITLES}\s+)+", "", name.strip(), flags=re.I)
    return name.strip(" .") or None


def plan_first_call(task: str) -> ToolCall | None:
    low = task.lower()
    if "countries" in low or "coverage" in low:
        return ToolCall("call_1", "list_countries", {})
    pid = ID_RE.search(task)
    if pid:
        return ToolCall("call_1", "get_profile", {"pep_id": pid.group(1)})
    m = re.search(r"\b(?:named|surname|called)\s+([A-Z][\w'\-]+)", task)
    if m and re.search(r"\b(find|list|browse|everyone|all)\b", low):
        args = {"query": m.group(1)}
        country = find_country(task)
        if country:
            args["country"] = country
        return ToolCall("call_1", "search_peps", args)
    name = find_name(task)
    if not name:
        return None
    args: dict = {"name": name}
    country = find_country(task[task.find(name) + len(name):] if name in task else task)
    if country:
        args["country"] = country
    dob = DATE_RE.search(task) or YEAR_RE.search(task)
    if dob:
        args["date_of_birth"] = dob.group(1)
    thr = THRESHOLD_RE.search(task)
    if thr:
        args["threshold"] = float(thr.group(1))
    return ToolCall("call_1", "screen_name", args)


def summarise(tool: str, payload: dict) -> str:
    if tool == "screen_name":
        matches = payload.get("matches") or []
        if not matches:
            return (f"No AfricaPEP record met the threshold for {payload.get('query')!r}. "
                    "This is not proof the person is not a PEP.")
        top = matches[0]
        extra = f", date of birth check: {top['dob_match']}" if top.get("dob_match") else ""
        return (f"{len(matches)} candidate(s) for {payload.get('query')!r}. Top: {top['matched_name']} "
                f"({top['pep_id']}, score {top['match_score']}, tier {top['pep_tier']}{extra}). "
                "Review before acting.")
    if tool == "get_profile":
        return f"Profile {payload.get('pep_id')}: {payload.get('full_name')}, {len(payload.get('positions') or [])} position(s)."
    if tool == "search_peps":
        return f"{payload.get('total')} record(s) match {payload.get('query')!r}."
    if tool == "list_countries":
        return f"AfricaPEP covers {payload.get('total_countries')} countries."
    return "Done."


class HeuristicModel:
    name = "heuristic"

    def __init__(self, profile_score: float = 0.85):
        self.profile_score = profile_score

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn:
        task = next(m["content"] for m in messages if m["role"] == "user")
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        if not tool_msgs:
            call = plan_first_call(task)
            if call is None:
                return ModelTurn(text="I could not find a name to screen in that request.")
            return ModelTurn(tool_calls=[call], stop_reason="tool_use")

        last = tool_msgs[-1]["results"][-1]
        if last.get("is_error"):
            return ModelTurn(text=f"The tool call failed: {last['content']}")
        payload = json.loads(last["content"])
        wants_profile = re.search(r"\b(profile|full record|details)\b", task, re.I)
        if last["name"] == "screen_name" and wants_profile and len(tool_msgs) == 1:
            matches = payload.get("matches") or []
            if matches and matches[0]["match_score"] >= self.profile_score:
                return ModelTurn(tool_calls=[ToolCall("call_2", "get_profile", {"pep_id": matches[0]["pep_id"]})],
                                 stop_reason="tool_use")
        return ModelTurn(text=summarise(last["name"], payload))


class NaiveModel:
    """Negative control: screens the whole request text and stops.

    A scorer that cannot tell this apart from a careful policy is not
    measuring anything, so the evaluator is run against it as well.
    """

    name = "naive"

    async def complete(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ModelTurn:
        task = next(m["content"] for m in messages if m["role"] == "user")
        if any(m["role"] == "tool" for m in messages):
            return ModelTurn(text="Done.")
        return ModelTurn(tool_calls=[ToolCall("call_1", "screen_name", {"name": task[:200]})], stop_reason="tool_use")
