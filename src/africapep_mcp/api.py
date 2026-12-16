"""Thin async client for the AfricaPEP REST API.

Every failure is turned into an ``APIError`` whose message is safe to show
to a model or a person. Transient failures (429, 502, 503, 504, connection
errors) are retried a bounded number of times.
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

import httpx

from africapep_mcp import __version__
from africapep_mcp.config import Settings

RETRYABLE_STATUS = {429, 502, 503, 504}
MAX_RETRY_AFTER_S = 5.0


class APIError(Exception):
    """A failure talking to the AfricaPEP API, with a readable message."""

    def __init__(self, message: str, *, status: int | None = None, kind: str = "api_error"):
        super().__init__(message)
        self.status = status
        self.kind = kind


class AfricaPEPClient:
    def __init__(self, settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings or Settings.from_env()
        headers = {"User-Agent": f"africapep-mcp/{__version__}", "Accept": "application/json"}
        if self.settings.api_key:
            headers["X-API-Key"] = self.settings.api_key
        self._http = httpx.AsyncClient(
            base_url=self.settings.api_url,
            headers=headers,
            timeout=self.settings.timeout_s,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        attempts = self.settings.max_retries + 1
        last_error: APIError | None = None
        for attempt in range(attempts):
            try:
                resp = await self._http.request(method, path, **kwargs)
            except httpx.TimeoutException:
                last_error = APIError(
                    f"The AfricaPEP API did not answer within {self.settings.timeout_s:g} seconds.",
                    kind="timeout",
                )
            except httpx.TransportError as exc:
                last_error = APIError(
                    f"Could not reach the AfricaPEP API at {self.settings.api_url} ({type(exc).__name__}).",
                    kind="unreachable",
                )
            else:
                if resp.status_code < 400:
                    try:
                        return resp.json()
                    except ValueError:
                        raise APIError("The AfricaPEP API returned a response that is not JSON.",
                                       status=resp.status_code, kind="bad_response")
                last_error = _error_from_response(resp)
                if resp.status_code not in RETRYABLE_STATUS:
                    raise last_error
                if attempt + 1 < attempts:
                    await asyncio.sleep(_retry_after(resp, attempt))
                    continue
                raise last_error
            if attempt + 1 < attempts:
                await asyncio.sleep(0.5 * (attempt + 1))
        assert last_error is not None
        raise last_error

    async def screen(self, name: str, country: str | None = None, date_of_birth: str | None = None,
                     threshold: float = 0.75, exclude_dob_mismatch: bool = False) -> dict:
        body: dict[str, Any] = {"name": name, "threshold": threshold}
        if country:
            body["country"] = country
        if date_of_birth:
            body["date_of_birth"] = date_of_birth
        if exclude_dob_mismatch:
            body["exclude_dob_mismatch"] = True
        return await self._request("POST", "/api/v1/screen", json=body)

    async def get_profile(self, pep_id: str) -> dict:
        return await self._request("GET", f"/api/v1/pep/{quote(pep_id, safe=':')}")

    async def search(self, query: str, country: str | None = None, limit: int = 10) -> dict:
        params: dict[str, Any] = {"q": query, "limit": limit}
        if country:
            params["country"] = country
        return await self._request("GET", "/api/v1/search", params=params)

    async def countries(self) -> dict:
        return await self._request("GET", "/api/v1/countries")

    async def health(self) -> dict:
        return await self._request("GET", "/health")


def _retry_after(resp: httpx.Response, attempt: int) -> float:
    value = resp.headers.get("Retry-After")
    if value:
        try:
            return min(float(value), MAX_RETRY_AFTER_S)
        except ValueError:
            pass
    return min(1.0 * (attempt + 1), MAX_RETRY_AFTER_S)


def _error_from_response(resp: httpx.Response) -> APIError:
    detail = ""
    try:
        payload = resp.json()
        raw = payload.get("detail") if isinstance(payload, dict) else None
        if isinstance(raw, str):
            detail = raw
        elif isinstance(raw, list) and raw:
            detail = "; ".join(str(item.get("msg", item)) for item in raw if isinstance(item, dict))
    except ValueError:
        pass
    code = resp.status_code
    if code == 404:
        return APIError(detail or "Not found.", status=code, kind="not_found")
    if code == 429:
        return APIError("The AfricaPEP API rate limit was reached. Wait a minute and try again.",
                        status=code, kind="rate_limited")
    if code in (400, 422):
        return APIError(f"The AfricaPEP API rejected the request: {detail or 'invalid input'}.",
                        status=code, kind="invalid_input")
    if code in (401, 403):
        return APIError("The AfricaPEP API refused access. Set AFRICAPEP_API_KEY if this deployment needs one.",
                        status=code, kind="unauthorized")
    if code >= 500:
        return APIError(f"The AfricaPEP API is having trouble (HTTP {code}). Try again shortly.",
                        status=code, kind="server_error")
    return APIError(f"The AfricaPEP API returned HTTP {code}: {detail}".rstrip(": "), status=code)
