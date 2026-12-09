"""The built-in tunnel exists so rented GPUs can report back. Requests that arrive through it
(Cloudflare adds Cf-Connecting-IP / Cf-Ray) may only reach the health check and the runner
callback routes; setup, sign-in and admin pages stay reachable only on your own network."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

TUNNEL_HEADERS = ("cf-connecting-ip", "cf-ray")
ALLOWED_EXACT = {"/api/health"}
ALLOWED_PREFIXES = ("/api/runner/",)


def is_tunnel_request(request: Request) -> bool:
    return any(h in request.headers for h in TUNNEL_HEADERS)


def allowed_through_tunnel(path: str) -> bool:
    return path in ALLOWED_EXACT or path.startswith(ALLOWED_PREFIXES)


def install_tunnel_gate(app: FastAPI) -> None:
    @app.middleware("http")
    async def _gate(request: Request, call_next):
        if is_tunnel_request(request) and not allowed_through_tunnel(request.url.path):
            return JSONResponse(status_code=404, content={"detail": "Not found."})
        return await call_next(request)
