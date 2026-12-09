"""The per-run tokens a rented GPU uses to report back and to fetch its training file.

token = hex(hmac_sha256(instance hmac_key, "<purpose>:<run_id>")). Nothing is stored: the API recomputes it.

Each token is bound to one purpose and accepted on one route only:
- "events": the Bearer token for POST /api/runner/runs/{id}/events (travels in an env var);
- "data": the ?token= of the training file URL (GET /api/runner/runs/{id}/data). A URL can end up in proxy or
  tunnel logs, so this token must never be able to post events.
"""

import hashlib
import hmac
from typing import Literal

Purpose = Literal["events", "data"]


def run_token(hmac_key: str, run_id: str, purpose: Purpose) -> str:
    return hmac.new(hmac_key.encode(), f"{purpose}:{run_id}".encode(), hashlib.sha256).hexdigest()


def check_run_token(hmac_key: str, run_id: str, token: str | None, purpose: Purpose) -> bool:
    if not token:
        return False
    return hmac.compare_digest(run_token(hmac_key, run_id, purpose).encode(), token.encode())
