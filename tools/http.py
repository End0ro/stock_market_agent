import time
from dataclasses import dataclass
from typing import Any

import requests


@dataclass
class Response:
    status: int | None
    body: Any | None
    error: str | None


def get_json(url, params=None, headers=None, timeout=20, _get=requests.get, _sleep=time.sleep) -> Response:
    """GET a URL and parse JSON. Retries once after 2s on HTTP 429. Never raises."""
    try:
        resp = _get(url, params=params, headers=headers, timeout=timeout)
        if resp.status_code == 429:
            _sleep(2)
            resp = _get(url, params=params, headers=headers, timeout=timeout)
    except Exception as exc:
        return Response(None, None, str(exc) or type(exc).__name__)
    try:
        return Response(resp.status_code, resp.json(), None)
    except Exception:
        return Response(resp.status_code, None, "invalid JSON")
