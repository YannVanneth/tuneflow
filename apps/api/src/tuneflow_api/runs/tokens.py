"""The per-run token a rented GPU uses to report back and to fetch its training file.

token = hex(hmac_sha256(instance hmac_key, run_id)). Nothing is stored: the API recomputes it.
"""

import hashlib
import hmac


def run_token(hmac_key: str, run_id: str) -> str:
    return hmac.new(hmac_key.encode(), run_id.encode(), hashlib.sha256).hexdigest()


def check_run_token(hmac_key: str, run_id: str, token: str | None) -> bool:
    if not token:
        return False
    return hmac.compare_digest(run_token(hmac_key, run_id).encode(), token.encode())
