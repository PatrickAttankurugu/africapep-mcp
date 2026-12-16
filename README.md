# africapep-mcp

An MCP server that lets AI agents screen names against [AfricaPEP](https://github.com/PatrickAttankurugu/AfricaPEP), an open dataset of politically exposed persons (PEPs) covering the 54 African countries. It also ships a framework-free agent loop with a full JSONL trace of every step, and a tool-call evaluation that scores runs from those traces.

- **MCP server**: four read-only tools over stdio or streamable HTTP, built on the official `mcp` Python SDK.
- **Agent loop**: about sixty lines, no LangChain or LangGraph. Works with Claude (official `anthropic` SDK) or any OpenAI-compatible endpoint.
- **Evaluation**: 17 screening cases with expected tool calls, arguments and outcomes. Runs offline against a recording of the live API, or live.

## Tools

| Tool | What it does |
|---|---|
| `screen_name(name, country?, date_of_birth?, threshold?, max_results?)` | Fuzzy and phonetic screening. Returns candidates sorted by score with `pep_id`, PEP tier, positions, aliases, sources and, when a date of birth is given, `dob_match` (exact, year, mismatch, unknown). |
| `get_profile(pep_id)` | The full record for one person: every position with dates, aliases, date of birth, sources. |
| `search_peps(query, country?, limit?)` | Keyword search, for browsing (for example every record with one surname in one country). |
| `list_countries()` | Coverage: ISO code, region and record count per country. |

All tools are annotated read-only and idempotent. Inputs are validated before any network call (ISO country codes, date format, id format). API failures come back to the model as readable tool errors: timeout, unreachable, rate limited (429 is retried once, honouring `Retry-After` up to 5 seconds), server error (502, 503 and 504 are retried), not found, invalid input.

Results are trimmed for agents: flag emojis and repeated fields are dropped, aliases are capped at five per match, and every screening and profile result carries a one-line reminder that a match is a lead for review.

## Install

Python 3.11 or later.

```bash
git clone https://github.com/PatrickAttankurugu/africapep-mcp
cd africapep-mcp
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[anthropic]"   # or plain "." for the server alone
```

Or run it without cloning, using [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/PatrickAttankurugu/africapep-mcp africapep-mcp
```

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `AFRICAPEP_API_URL` | `https://api-pep.102-37-18-200.sslip.io` | Base URL of an AfricaPEP API. Point it at your own deployment for production use. |
| `AFRICAPEP_API_KEY` | unset | Sent as `X-API-Key` when set. The public screening routes do not need one. |
| `AFRICAPEP_TIMEOUT` | `20` | Seconds per request. |
| `AFRICAPEP_MAX_RETRIES` | `1` | Retries for 429, 502, 503, 504 and connection errors. |

The server sets the `httpx` logger to WARNING so screened names are not written to logs.

## Connect a client

### Claude Desktop

Add to `claude_desktop_config.json` (Settings, Developer, Edit Config):

```json
{
  "mcpServers": {
    "africapep": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/PatrickAttankurugu/africapep-mcp", "africapep-mcp"]
    }
  }
}
```

With a local clone, use the virtual environment's Python instead:

```json
{
  "mcpServers": {
    "africapep": {
      "command": "/path/to/africapep-mcp/.venv/bin/python",
      "args": ["-m", "africapep_mcp.server"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add africapep -- uvx --from git+https://github.com/PatrickAttankurugu/africapep-mcp africapep-mcp
```

### Cursor

`~/.cursor/mcp.json` (or `.cursor/mcp.json` in a project):

```json
{
  "mcpServers": {
    "africapep": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/PatrickAttankurugu/africapep-mcp", "africapep-mcp"]
    }
  }
}
```

### VS Code

`.vscode/mcp.json`:

```json
{
  "servers": {
    "africapep": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "git+https://github.com/PatrickAttankurugu/africapep-mcp", "africapep-mcp"]
    }
  }
}
```

### Streamable HTTP

```bash
africapep-mcp --transport http --host 127.0.0.1 --port 8765
# endpoint: http://127.0.0.1:8765/mcp
```

## The agent loop

`src/africapep_mcp/agent/loop.py` is the whole loop: list the server's tools, send the task to the model, run each tool call through MCP, feed results back, stop when the model answers without a tool call or after `max_steps`. Tool errors and transport failures go back to the model as error results; they do not crash the run.

```bash
africapep-agent "Screen Ellen Johnson Sirleaf from Liberia and pull her full profile"                       # rule-based stand-in, free
ANTHROPIC_API_KEY=... africapep-agent "..." --provider anthropic                                          # Claude, default claude-opus-5-5
OPENAI_MODEL=... OPENAI_API_KEY=... OPENAI_BASE_URL=... africapep-agent "..." --provider openai            # any OpenAI-compatible server
```

The CLI starts the MCP server as a subprocess over stdio, the same way Claude Desktop does.

The Claude adapter uses adaptive thinking and sends the assistant content back exactly as received, so thinking blocks survive across turns. `ANTHROPIC_MODEL` overrides the model.

### Trace format

One JSON object per line. Every line has `run_id`, `seq`, `ts` and `event`.

| Event | Fields |
|---|---|
| `run_start` | task, model, tools, max_steps |
| `model_request` | step, n_messages |
| `model_response` | step, text, stop_reason, tool_calls (id, name, arguments), usage, latency_ms |
| `tool_call` | step, call_id, name, arguments |
| `tool_result` | step, call_id, name, is_error, content, latency_ms |
| `model_error` | step, error, latency_ms |
| `run_end` | status (completed, refusal, max_steps, model_error), steps, final_text |

### Example transcript

Live run on 16 December 2026 with the rule-based model (`traces/example.jsonl`, results shortened here):

```text
seq 3  model_response  tool_calls=[screen_name {"name": "Ellen Johnson Sirleaf", "country": "LR"}]
seq 5  tool_result     screen_name: 1 match, wd:Q43179 "Ellen Johnson Sirleaf", score 1.0, tier 1,
                       nationality LR, date of birth 1938-10-29
seq 7  model_response  tool_calls=[get_profile {"pep_id": "wd:Q43179"}]
seq 9  tool_result     get_profile: 5 positions, including President of Liberia 2006-01-16 to 2018-01-22
seq 11 model_response  "Profile wd:Q43179: Ellen Johnson Sirleaf, 5 position(s)."
seq 12 run_end         status=completed steps=3
```

## Evaluation

`evals/cases.json` holds 17 cases in eight groups: exact match, title stripping ("President", "Dr."), transliteration and spelling variants (Qaddafi, Obasanjoh), country aliases ("Ivory Coast"), no match, ambiguous common names, date-of-birth mismatch, a threshold argument, a two-step screen-then-profile chain, direct lookup, keyword search and coverage.

Each case names the expected tool sequence, the expected arguments (`null` means the argument must be absent) and the expected outcome. The scorer reads only the JSONL traces and reports three checks per case:

- **Tool selection**: the tools called, in order, equal the expected sequence.
- **Arguments**: every expected argument matches. Names are compared ignoring case and spacing; country codes ignoring case.
- **Outcome**: the tool result has the expected shape (a match whose name contains an expected string with the right nationality, no match, at least N candidates, a `dob_match` value, a profile).

```bash
python -m africapep_mcp.evals                          # offline, replays evals/fixtures/api_cassette.json
python -m africapep_mcp.evals --backend live           # live public API, one request per second
python -m africapep_mcp.evals --backend live --record  # live, and refresh the recording
python -m africapep_mcp.evals --provider anthropic --model claude-sonnet-5-5 --backend live   # a real model (paid calls)
```

Each run writes `evals/results/<backend>-<label>.md` and `.json`. The JSON `meta.usage` block holds model calls, input and output tokens, median latencies and, for Claude models, a cost estimate from list prices, all computed from the traces.

### Results with Claude (measured 16 December 2026)

Both runs used the live public API (read only, one request per second), the system prompt in `loop.py`, adaptive thinking at effort `medium`, and the 17 cases above. Tokens are summed over every model call in the run; cost is estimated from Anthropic list prices (Sonnet 5.5 USD 2 / 10 per million input / output tokens, Haiku 5.5 USD 0.10 / 0.50). Median latency is per case, from `run_start` to `run_end`, so it includes the AfricaPEP calls.

| Model | Date | Tool selection | Arguments | Outcome | All three | Model calls | Input tokens | Output tokens | Est. cost (USD) | Median latency per case | Median per model call |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 2026-12-16 | 17/17 | 17/17 | 17/17 | 17/17 | 35 | 110,496 | 10,547 | 0.33 | 8.7 s | 2.0 s |
| claude-haiku-5-5 | 2026-12-16 | 17/17 | 17/17 | 17/17 | 17/17 | 35 | 110,646 | 13,125 | 0.018 | 8.1 s | 1.7 s |

Per-case tables: `evals/results/live-anthropic-claude-sonnet-5-5.md` and `live-anthropic-claude-haiku-5-5.md`. Full traces (model text, tool calls, tool results, usage, latency; no request headers or keys): `evals/results/traces-live-anthropic-*/`.

What this shows and what it does not:

- Both models chose the right tools, passed the right arguments (ISO codes for "Ivory Coast", titles stripped, the threshold and date of birth passed through) and stopped after the expected number of calls on every case. All 34 runs ended `completed`.
- The case set no longer separates models: a small model scores the same as a mid-size one at about one eighteenth of the cost. Seventeen cases with clear instructions are a regression check for the server and its tool descriptions, not a benchmark. The harder cases listed under "What I would change" are the next step.
- One run per model. No repeat runs, so no variance figure.

### Harness checks (stand-in models, measured 16 December 2026)

The two models below are deterministic stand-ins, not language models: `heuristic` parses the request with regular expressions and calls tools as a model would; `naive` screens the whole request text and stops. They test the server, the loop and the scorer, and run free in CI. Their scores say nothing about how a language model would do.

| Run | Backend | API calls | Tool selection | Arguments | Outcome | All three |
|---|---|---|---|---|---|---|
| heuristic (stand-in) | live public API | 18 | 17/17 | 17/17 | 17/17 | 17/17 |
| heuristic (stand-in) | replay of that recording | 0 | 17/17 | 17/17 | 17/17 | 17/17 |
| naive (stand-in, negative control) | replay | 0 | 13/17 | 0/17 | 0/17 | 0/17 |

The naive control's outcome column is 0/17 partly because its requests are not in the recording; the tool selection and argument columns are the meaningful ones for it. Its 13/17 on selection is the share of cases whose only expected call is `screen_name`, which shows why argument checks matter as much as tool choice.

What the live run showed:

- **The public deployment is behind the AfricaPEP repository.** On the first live run `dob-01` failed: the deployed API (version 1.1.0 per `/health`) ignores `date_of_birth` and returns no `dob_match`, although the repository's `main` branch implements it. The MCP server now computes `dob_match` itself with the same rules when the API leaves it out, and marks those results `dob_match_source: "mcp_server"`. Detailed per-case tables: `evals/results/`.
- `screen_name` on the deployed API returns empty `sources` for matches where `get_profile` returns Wikidata sources, and marks every position in a screening result as current. Agents should call `get_profile` before relying on dates or sources.

Per-case tables and the full traces of the live run are in `evals/results/`.

### Client smoke test (16 December 2026)

`scripts/smoke_stdio.py` checks the server the way a client sees it: it starts `python -m africapep_mcp.server` as a subprocess with the official MCP client (`stdio_client` and `ClientSession`), initialises, lists the tools and calls `screen_name` for Paul Kagame with country `RW` against the live public API.

```text
server: africapep 0.1.0, protocol 2025-11-25
tools: screen_name, get_profile, search_peps, list_countries
screen_name: is_error=False, 1 match(es), 2973 ms
top: wd:Q1231345 Paul Kagame (RW), score 1.0, tier 1
```

## Tests

```bash
pip install -e ".[dev]"
pytest
```

55 tests, all with the API mocked or replayed: the HTTP client's error mapping and retries, every tool through an in-process MCP client, the server over a real stdio subprocess, the loop (tool errors, unknown tools, parallel calls, step limit, model errors, refusals), both provider wire formats, the rule-based parser, the scorer, and the full offline eval. CI runs them on Python 3.11 and 3.12 (`.github/workflows/ci.yml`).

## Architecture

```text
 Claude Desktop / Claude Code / Cursor / VS Code          africapep-agent (this repo)
                 |                                         loop.py + models.py + trace.py
                 |  MCP over stdio or streamable HTTP          |  MCP (stdio, HTTP or in-process)
                 v                                             v
        +--------------------------------------------------------------+
        |  server.py   screen_name  get_profile  search_peps  list_countries
        |              input validation, ToolError messages
        |  shaping.py  trims payloads, adds dob_match when the API omits it
        |  api.py      httpx client, timeouts, bounded retries, error mapping
        +--------------------------------------------------------------+
                                   |  HTTPS
                                   v
                    AfricaPEP REST API (/api/v1/screen, /pep/{id}, /search, /countries)

 evals.py: cases.json -> agent loop -> JSONL traces -> scorer -> evals/results/*.md
```

## What I would change

- Run one open-weight model on the OpenAI-compatible path and publish it next to the Claude rows.
- Grow the case set past 17, with harder cases: names in Arabic script, initials only, women listed under a maiden name, and requests that should not trigger a tool at all.
- Add a batch screening tool once the API's `/screen/batch` route is on the public deployment, and an `exclude_dob_mismatch` option.
- Return MCP structured output with a declared output schema, so clients can render matches without parsing JSON text.
- Redeploy the public AfricaPEP API from `main` so date-of-birth matching runs server-side, then remove the fallback here.

## Responsible use

PEP screening is a starting point for due diligence, not a verdict. A match means a name is similar to a record in an open dataset built from public sources such as Wikidata; it does not mean the person is a PEP, and it says nothing about wrongdoing. An empty result does not mean the person is not a PEP: coverage is incomplete and data can be out of date. Confirm identity with other information (date of birth, nationality, role) and follow your own compliance procedures before acting. Do not use the results to make automated decisions about people.

The server sends screened names to the configured AfricaPEP API. For real customer data, run your own AfricaPEP deployment and set `AFRICAPEP_API_URL`.

## License

MIT. AfricaPEP itself is a separate MIT-licensed project.
