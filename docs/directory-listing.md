# Directory listing draft

Draft text for submitting africapep-mcp to an MCP server directory. Not submitted yet. Submit only after the repository is public.

Candidate directories: the official MCP Registry (registry.modelcontextprotocol.io, needs a `server.json` and a PyPI package or other published artifact), Smithery (smithery.ai), Glama (glama.ai/mcp/servers), and the community list at github.com/punkpeye/awesome-mcp-servers (pull request under "Finance & Fintech").

## Name

AfricaPEP

## One-line description (under 100 characters)

Screen names against AfricaPEP, an open dataset of politically exposed persons in Africa.

## Short description

AfricaPEP MCP server lets AI agents screen people against AfricaPEP, an open-source dataset of politically exposed persons (PEPs) covering the 54 African countries. Fuzzy and phonetic matching finds spelling and transliteration variants, optional date-of-birth checks mark each match exact, year, mismatch or unknown, and every result links back to its record. Read-only, no API key needed for the public instance, and you can point it at your own AfricaPEP deployment.

## Tools

- `screen_name`: screen a name, with optional country, date of birth and threshold
- `get_profile`: full record for one person, with positions, dates and sources
- `search_peps`: keyword search across records
- `list_countries`: coverage by country

## Category and tags

Finance / Compliance. Tags: pep, aml, kyc, sanctions-screening, due-diligence, africa, compliance

## Install

```bash
uvx --from git+https://github.com/PatrickAttankurugu/africapep-mcp africapep-mcp
```

## Configuration

- `AFRICAPEP_API_URL` (optional): your own AfricaPEP API. Defaults to the public instance.
- `AFRICAPEP_API_KEY` (optional): sent as `X-API-Key`.

## Responsible use line

Results are leads for human review, not findings. A match does not mean a person is a PEP or did anything wrong, and no match does not mean they are not one.

## Links

- Repository: https://github.com/PatrickAttankurugu/africapep-mcp
- AfricaPEP: https://github.com/PatrickAttankurugu/AfricaPEP
- License: MIT

## Checklist before submitting

1. Make the repository public.
2. Confirm the public API URL in the README still answers (`/health`).
3. Test the Claude Desktop and one other client config from the README on a clean machine.
4. For the official registry: publish to PyPI, add `server.json`, run `mcp-publisher publish`.
