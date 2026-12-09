"""Where the app gets a VastClient. The HTTP client itself lives in client.py (estimator/pricing task)."""

from tuneflow_api.providers.vast.types import VastClient


def get_vast_client(api_key: str) -> VastClient:
    from tuneflow_api.providers.vast.client import VastHttpClient

    return VastHttpClient(api_key)
