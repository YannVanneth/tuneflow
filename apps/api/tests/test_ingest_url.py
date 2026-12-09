import asyncio

import httpx
import pytest
import respx

from tuneflow_api.ingest import url_fetch
from tuneflow_api.ingest.extract import IngestError
from tuneflow_api.ingest.url_fetch import fetch_url, is_blocked_ip

PUBLIC = "93.184.216.34"


@pytest.fixture()
def dns(monkeypatch):
    table: dict[str, list[str]] = {"public.example": [PUBLIC]}

    async def fake_resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("no such host")
        return table[host]

    monkeypatch.setattr(url_fetch, "resolve_host", fake_resolve)
    return table


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "127.8.9.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
    "0.0.0.0", "224.0.0.1", "239.255.255.250", "255.255.255.255", "240.0.0.1", "198.18.0.1",
    "::1", "::", "fe80::1", "fc00::1", "fd12::1", "ff02::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1",
    "64:ff9b::7f00:1", "2002:7f00:1::1", "2001:db8::1",
])
def test_private_and_special_addresses_are_blocked(ip):
    assert is_blocked_ip(ip)


@pytest.mark.parametrize("ip", [PUBLIC, "8.8.8.8", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(ip):
    assert not is_blocked_ip(ip)


def run(coro):
    return asyncio.run(coro)


def code_of(url: str) -> str:
    with pytest.raises(IngestError) as e:
        run(fetch_url(url))
    return e.value.code


@respx.mock
def test_fetch_connects_to_the_checked_address_with_the_real_host_name(dns):
    route = respx.get(f"https://{PUBLIC}/faq?x=1").mock(
        return_value=httpx.Response(200, text="<p>hi</p>", headers={"content-type": "text/html; charset=utf-8"}))
    got = run(fetch_url("https://public.example/faq?x=1"))
    assert got.ext == ".html" and got.body == b"<p>hi</p>"
    sent = route.calls.last.request
    assert sent.headers["host"] == "public.example"
    assert sent.extensions.get("sni_hostname") == "public.example"


@respx.mock
def test_blocked_and_odd_urls(dns):
    dns["inside.example"] = ["10.0.0.5"]
    dns["mixed.example"] = [PUBLIC, "192.168.0.10"]
    assert code_of("http://127.0.0.1/") == "url_blocked"
    assert code_of("http://169.254.169.254/latest/meta-data/") == "url_blocked"
    assert code_of("http://[::1]:8000/") == "url_blocked"
    assert code_of("http://inside.example/") == "url_blocked"
    assert code_of("http://mixed.example/") == "url_blocked"
    assert code_of("file:///etc/passwd") == "url_blocked"
    assert code_of("ftp://public.example/x") == "url_blocked"
    assert code_of("http://nowhere.example/") == "url_unreachable"
    assert code_of("not a url at all") == "url_unreachable"


@respx.mock
def test_every_redirect_hop_is_checked(dns):
    dns["localhost"] = ["127.0.0.1"]
    respx.get(f"https://{PUBLIC}/to-local").mock(
        return_value=httpx.Response(302, headers={"location": "http://localhost:8080/admin"}))
    respx.get(f"https://{PUBLIC}/to-file").mock(
        return_value=httpx.Response(301, headers={"location": "file:///etc/passwd"}))
    respx.get(f"https://{PUBLIC}/loop").mock(return_value=httpx.Response(302, headers={"location": "/loop"}))
    respx.get(f"https://{PUBLIC}/to-ip").mock(
        return_value=httpx.Response(307, headers={"location": "http://169.254.169.254/"}))
    assert code_of("https://public.example/to-local") == "url_blocked"
    assert code_of("https://public.example/to-file") == "url_blocked"
    assert code_of("https://public.example/to-ip") == "url_blocked"
    assert code_of("https://public.example/loop") == "url_unreachable"


@respx.mock
def test_relative_redirect_is_followed_and_size_and_type_are_limited(dns, monkeypatch):
    respx.get(f"https://{PUBLIC}/old").mock(return_value=httpx.Response(301, headers={"location": "/new"}))
    respx.get(f"https://{PUBLIC}/new").mock(
        return_value=httpx.Response(200, text="plain words", headers={"content-type": "text/plain"}))
    got = run(fetch_url("https://public.example/old"))
    assert got.url == "https://public.example/new" and got.ext == ".txt"

    monkeypatch.setattr(url_fetch, "MAX_BYTES", 100)
    respx.get(f"https://{PUBLIC}/big").mock(
        return_value=httpx.Response(200, content=b"x" * 500, headers={"content-type": "text/html"}))
    assert code_of("https://public.example/big") == "url_unreachable"
    respx.get(f"https://{PUBLIC}/app").mock(
        return_value=httpx.Response(200, content=b"\0", headers={"content-type": "application/octet-stream"}))
    assert code_of("https://public.example/app") == "unsupported_file"
    respx.get(f"https://{PUBLIC}/gone").mock(return_value=httpx.Response(404))
    assert code_of("https://public.example/gone") == "url_unreachable"


def test_whole_fetch_has_one_deadline(dns, monkeypatch):
    monkeypatch.setattr(url_fetch, "TIMEOUT_S", 0.2)

    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(100):
                await asyncio.sleep(0.05)  # each piece arrives in time, the whole page does not
                yield b"x"

    def handler(request):
        return httpx.Response(200, headers={"content-type": "text/html"}, stream=SlowStream())

    with pytest.raises(IngestError) as e:
        run(fetch_url("https://public.example/slow", transport=httpx.MockTransport(handler)))
    assert e.value.code == "url_unreachable"
