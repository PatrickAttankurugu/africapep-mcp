"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_API_URL = "https://api-pep.102-37-18-200.sslip.io"


@dataclass(frozen=True)
class Settings:
    api_url: str = DEFAULT_API_URL
    api_key: str | None = None
    timeout_s: float = 20.0
    max_retries: int = 1

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            api_url=os.environ.get("AFRICAPEP_API_URL", DEFAULT_API_URL).rstrip("/"),
            api_key=os.environ.get("AFRICAPEP_API_KEY") or None,
            timeout_s=float(os.environ.get("AFRICAPEP_TIMEOUT", "20")),
            max_retries=int(os.environ.get("AFRICAPEP_MAX_RETRIES", "1")),
        )
