"""Fetch a web page someone added as a source, without letting the address reach the server's own network.

For every hop (the first address and each redirect):
- only http and https;
- the host name is resolved here, and the page is refused if ANY address it resolves to is not a public
  one (private, loopback, link-local, shared, multicast, reserved, documentation, ... in IPv4 or IPv6,
  including IPv4 hidden inside IPv6 forms);
- the connection goes to the address that was checked (the Host header and TLS name stay the real host
  name), so a second DNS answer cannot swap in a private address (DNS rebinding).
Redirects are followed by hand (at most MAX_REDIRECTS), with a 20 s timeout and a 10 MB size limit.
"""

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from tuneflow_api.ingest.extract import IngestError

MAX_BYTES = 10 * 1024 * 1024
TIMEOUT_S = 20.0
MAX_REDIRECTS = 5
USER_AGENT = "Mozilla/5.0 (compatible; training-data-reader/1.0)"
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")

# Content type -> the file extension extract_text reads it as.
CONTENT_TYPES = {
    "text/html": ".html", "application/xhtml+xml": ".html", "text/plain": ".txt", "text/markdown": ".md",
    "text/csv": ".csv", "application/pdf": ".pdf",
}


@dataclass(frozen=True)
class Fetched:
    url: str  # the final address, after redirects
    ext: str  # how to read the body: ".html", ".txt", ".pdf", ...
    body: bytes


def _embedded_v4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip.teredo is not None:
        return ip.teredo[1]
    if ip in _NAT64 or ip in _NAT64_LOCAL:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    if int(ip) >> 32 == 0 and int(ip) > 1:  # deprecated IPv4-compatible ::a.b.c.d
        return ipaddress.IPv4Address(int(ip))
    return None


def is_blocked_ip(address: str) -> bool:
    """True unless the address is an ordinary public unicast address."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])  # drop an IPv6 zone id
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address):
        inner = _embedded_v4(ip)
        if inner is not None and is_blocked_ip(str(inner)):
            return True
        if ip in _NAT64_LOCAL:
            return True
    return (not ip.is_global or ip.is_multicast or ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_unspecified)


async def resolve_host(host: str, port: int) -> list[str]:
    """Every address the host name resolves to. Raises OSError when it does not resolve."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(info[4][0] for info in infos))


async def _checked_target(url: str) -> tuple[str, str, str]:
    """(url to connect to, with the checked IP as host; Host header value; TLS server name)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise IngestError("url_unreachable", "bad url") from None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        if not scheme or "." in scheme:  # "example.com/page" with no scheme, or not a URL at all
            raise IngestError("url_unreachable", "not a web address")
        raise IngestError("url_blocked", f"scheme {scheme}")
    try:  # international names go over the wire in their ASCII (punycode) form
        name = (parts.hostname or "").encode("idna").decode("ascii") if parts.hostname else ""
    except UnicodeError:
        raise IngestError("url_unreachable", "bad host name") from None
    host = name.rstrip(".")
    if not host:
        raise IngestError("url_unreachable", "no host")
    port = port or (443 if scheme == "https" else 80)
    try:
        literal = ipaddress.ip_address(host.split("%", 1)[0])
        addresses = [str(literal)]
    except ValueError:
        try:
            addresses = await resolve_host(host, port)
        except (OSError, UnicodeError):
            raise IngestError("url_unreachable", "host does not resolve") from None
    if not addresses:
        raise IngestError("url_unreachable", "host does not resolve")
    blocked = [a for a in addresses if is_blocked_ip(a)]
    if blocked:
        raise IngestError("url_blocked", f"{host} -> {blocked[0]}")
    ip = addresses[0]
    ip_host = f"[{ip}]" if ":" in ip else ip
    default_port = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    netloc = ip_host if default_port else f"{ip_host}:{port}"
    shown = f"[{name}]" if ":" in name else name  # an IPv6 literal keeps its brackets in the Host header
    host_header = shown if default_port else f"{shown}:{port}"
    target = urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))
    return target, host_header, host


async def fetch_url(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> Fetched:
    """Download a public web page. Raises IngestError(url_blocked | url_unreachable | unsupported_file).
    TIMEOUT_S bounds the whole download, redirects included (httpx's own timeout is per read)."""
    try:
        async with asyncio.timeout(TIMEOUT_S):
            return await _fetch(url, transport)
    except TimeoutError:
        raise IngestError("url_unreachable", "timed out") from None


async def _fetch(url: str, transport: httpx.AsyncBaseTransport | None) -> Fetched:
    current = url.strip()
    async with httpx.AsyncClient(follow_redirects=False, timeout=TIMEOUT_S, trust_env=False,
                                 transport=transport) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            target, host_header, sni = await _checked_target(current)
            headers = {"Host": host_header, "User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9,*/*;q=0.5"}
            try:
                request = client.build_request("GET", target, headers=headers, extensions={"sni_hostname": sni})
                response = await client.send(request, stream=True)
                try:
                    if response.is_redirect:
                        location = response.headers.get("location", "")
                        if not location:
                            raise IngestError("url_unreachable", "redirect without location")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise IngestError("url_unreachable", f"status {response.status_code}")
                    ctype = response.headers.get("content-type", "text/html").split(";")[0].strip().lower()
                    ext = CONTENT_TYPES.get(ctype)
                    if ext is None:
                        raise IngestError("unsupported_file", f"content type {ctype}")
                    declared = response.headers.get("content-length", "")
                    if declared.isdigit() and int(declared) > MAX_BYTES:
                        raise IngestError("url_unreachable", "page over the size limit")
                    body = bytearray()
                    async for part in response.aiter_bytes():
                        body += part
                        if len(body) > MAX_BYTES:
                            raise IngestError("url_unreachable", "page over the size limit")
                    return Fetched(url=current, ext=ext, body=bytes(body))
                finally:
                    await response.aclose()
            except httpx.HTTPError as exc:
                raise IngestError("url_unreachable", type(exc).__name__) from None
    raise IngestError("url_unreachable", "too many redirects")
