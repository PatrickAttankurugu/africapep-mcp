"""MCP server exposing AfricaPEP screening tools.

Run over stdio (default, for Claude Desktop, Claude Code, Cursor, VS Code):

    africapep-mcp

or over streamable HTTP:

    africapep-mcp --transport http --port 8765
"""

from __future__ import annotations

import argparse
import logging
import re
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from africapep_mcp import __version__, shaping
from africapep_mcp.api import AfricaPEPClient, APIError

INSTRUCTIONS = (
    "Tools for screening people against AfricaPEP, an open dataset of politically exposed "
    "persons (PEPs) across the 54 African countries. Use screen_name to check a person, "
    "get_profile to read one record in full, search_peps for keyword lookups, and "
    "list_countries for coverage. Results are candidates for human review, never a verdict."
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
DOB_RE = re.compile(r"^\d{4}(-\d{2}-\d{2})?$")
PEP_ID_RE = re.compile(r"^[A-Za-z0-9:_\-.]{1,64}$")


def _check_country(country: str | None) -> str | None:
    if country is None or country == "":
        return None
    if not COUNTRY_RE.match(country):
        raise ToolError(f"country must be an ISO 3166-1 alpha-2 code such as GH or NG, got {country!r}.")
    return country.upper()


def build_server(client: AfricaPEPClient | None = None) -> MCPServer:
    """Build the server. Pass a client to inject a test transport or settings."""
    state: dict[str, AfricaPEPClient] = {}

    def api() -> AfricaPEPClient:
        if client is not None:
            return client
        if "client" not in state:
            state["client"] = AfricaPEPClient()
        return state["client"]

    server = MCPServer(name="africapep", title="AfricaPEP screening", version=__version__,
                       instructions=INSTRUCTIONS, website_url="https://github.com/PatrickAttankurugu/AfricaPEP")

    @server.tool(annotations=READ_ONLY)
    async def screen_name(
        name: Annotated[str, Field(min_length=2, max_length=200,
                                   description="Full name of the person to screen, without titles such as President or Dr.")],
        country: Annotated[str | None, Field(description="Optional ISO 3166-1 alpha-2 code to restrict matches, e.g. GH, NG, KE.")] = None,
        date_of_birth: Annotated[str | None, Field(description="Optional date of birth, YYYY-MM-DD or YYYY. Each match is then marked exact, year, mismatch or unknown.")] = None,
        threshold: Annotated[float, Field(ge=0.5, le=1.0, description="Minimum match score from 0.5 to 1.0. Default 0.75. Raise it for fewer, closer matches.")] = 0.75,
        max_results: Annotated[int, Field(ge=1, le=25, description="Maximum matches to return. Default 10.")] = 10,
    ) -> dict:
        """Screen a person's name against the AfricaPEP politically exposed persons dataset.

        Uses fuzzy and phonetic matching, so spelling and transliteration variants are found.
        Returns candidate matches sorted by score, each with pep_id, score, PEP tier, positions,
        aliases and sources. An empty list means no record met the threshold; it does not prove
        the person is not a PEP.
        """
        country_code = _check_country(country)
        dob = date_of_birth.strip() if date_of_birth else None
        if dob and not DOB_RE.match(dob):
            raise ToolError("date_of_birth must be YYYY-MM-DD or YYYY.")
        try:
            raw = await api().screen(name.strip(), country_code, dob, threshold)
        except APIError as exc:
            raise ToolError(str(exc)) from exc
        return shaping.shape_screening(raw, max_results, dob)

    @server.tool(annotations=READ_ONLY)
    async def get_profile(
        pep_id: Annotated[str, Field(description="The pep_id from a screen_name or search_peps result, e.g. wd:Q718601.")],
    ) -> dict:
        """Get the full AfricaPEP record for one person: all positions held with dates, aliases,
        date of birth, PEP tier, active status and source links."""
        pep_id = pep_id.strip()
        if not PEP_ID_RE.match(pep_id):
            raise ToolError("pep_id looks malformed. Use the pep_id value returned by screen_name.")
        try:
            raw = await api().get_profile(pep_id)
        except APIError as exc:
            if exc.kind == "not_found":
                raise ToolError(f"No AfricaPEP profile has the id {pep_id!r}.") from exc
            raise ToolError(str(exc)) from exc
        return shaping.shape_profile(raw)

    @server.tool(annotations=READ_ONLY)
    async def search_peps(
        query: Annotated[str, Field(min_length=1, max_length=200, description="Keywords: a surname, part of a name, or a role.")],
        country: Annotated[str | None, Field(description="Optional ISO 3166-1 alpha-2 country code.")] = None,
        limit: Annotated[int, Field(ge=1, le=50, description="Maximum results. Default 10.")] = 10,
    ) -> dict:
        """Keyword search over AfricaPEP records (exact words, not fuzzy). Use it to browse,
        for example every record with a given surname in one country. To check whether a
        specific person is a PEP, use screen_name instead."""
        country_code = _check_country(country)
        try:
            raw = await api().search(query.strip(), country_code, limit)
        except APIError as exc:
            raise ToolError(str(exc)) from exc
        return shaping.shape_search(raw)

    @server.tool(annotations=READ_ONLY)
    async def list_countries() -> dict:
        """List the countries AfricaPEP covers, with ISO code, region and record count for each."""
        try:
            raw = await api().countries()
        except APIError as exc:
            raise ToolError(str(exc)) from exc
        return shaping.shape_countries(raw)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="africapep-mcp", description="AfricaPEP MCP server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    # httpx logs full request URLs at INFO, which would write screened names to logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    server = build_server()
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
