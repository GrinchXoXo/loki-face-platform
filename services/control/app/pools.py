"""GPU pools. A pool is a place an engine runs; the control plane only asks 'are you warm?'.

ModalPool: serverless GPU that scales to zero. A health request wakes a container; while it
boots (and loads weights from a mounted volume) the API answers 202 and the app polls.
"""

from __future__ import annotations

from typing import Literal, Protocol

import httpx

Warmth = Literal["ready", "warming"]


class Pool(Protocol):
    ws_url: str

    def warm(self) -> Warmth: ...


class HttpPool:
    """Works for Modal web endpoints and for a local container alike: GET health, 200 = warm."""

    def __init__(self, health_url: str, ws_url: str, timeout: float = 2.5):
        self.health_url, self.ws_url, self.timeout = health_url, ws_url, timeout

    def warm(self) -> Warmth:
        try:
            r = httpx.get(self.health_url, timeout=self.timeout)
            if r.status_code == 200 and r.json().get("active_sessions", 0) < r.json().get("capacity", 1):
                return "ready"
        except (httpx.HTTPError, ValueError):
            pass
        return "warming"  # the request itself started a cold container
