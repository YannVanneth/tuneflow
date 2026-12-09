import httpx
import respx

from tests.test_auth_setup import create_admin


@respx.mock
def test_vast_key_test_ok(client):
    create_admin(client)
    respx.get("https://console.vast.ai/api/v0/users/current/").mock(
        return_value=httpx.Response(200, json={"credit": 12.5})
    )
    r = client.post("/api/settings/vast/test", json={"api_key": "k"}).json()
    assert r["ok"] is True and "12.50" in r["message"]


@respx.mock
def test_vast_key_test_bad_key_uses_stored_when_blank(client):
    create_admin(client)
    client.put("/api/settings/vast", json={"api_key": "stored"})
    route = respx.get("https://console.vast.ai/api/v0/users/current/").mock(return_value=httpx.Response(401))
    r = client.post("/api/settings/vast/test", json={"api_key": ""}).json()
    assert r["ok"] is False
    assert route.calls[0].request.headers["authorization"] == "Bearer stored"


@respx.mock
def test_llm_anthropic_test(client):
    create_admin(client)
    respx.post("https://api.anthropic.com/v1/messages").mock(return_value=httpx.Response(200, json={}))
    r = client.post("/api/settings/llm/test", json={"provider": "anthropic", "api_key": "a", "model": "claude-haiku-5-5"}).json()
    assert r["ok"] is True


@respx.mock
def test_public_url_custom(client):
    create_admin(client)
    respx.get("https://tf.example.com/api/health").mock(return_value=httpx.Response(200, json={"ok": True}))
    r = client.post("/api/settings/public_url/test", json={"mode": "custom", "custom_url": "https://tf.example.com/"}).json()
    assert r["ok"] is True


def test_google_client_id_validated(client):
    create_admin(client)
    r = client.post("/api/settings/google/test", json={"client_id": "abc", "client_secret": "s"}).json()
    assert r["ok"] is False


@respx.mock
def test_public_url_tunnel_not_ready(client):
    create_admin(client)
    respx.get("http://tunnel:2000/quicktunnel").mock(side_effect=httpx.ConnectError("down"))
    r = client.post("/api/settings/public_url/test", json={"mode": "tunnel"}).json()
    assert r == {"ok": False, "message": "The built-in tunnel is not running yet. Wait a few seconds and try again."}
