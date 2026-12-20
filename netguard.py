"""Proteção contra SSRF: só busca URLs públicas (a URL vem do usuário ou de dados de leads)."""
import ipaddress
import socket
from urllib.parse import urlparse

import httpx


class UnsafeURL(ValueError):
    pass


def assert_public_url(url: str) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise UnsafeURL("URL inválida (use http ou https)")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror:
        raise UnsafeURL(f"host não resolve: {p.hostname}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise UnsafeURL("endereço interno/reservado não permitido")


def safe_get_text(url: str, headers: dict | None = None, max_bytes: int = 1_500_000,
                  max_redirects: int = 3, timeout: float = 15) -> str:
    """GET com validação a cada redirecionamento e limite de tamanho."""
    for _ in range(max_redirects + 1):
        assert_public_url(url)
        with httpx.stream("GET", url, headers=headers, timeout=timeout, follow_redirects=False) as r:
            if r.is_redirect:
                loc = r.headers.get("location")
                if not loc:
                    raise UnsafeURL("redirecionamento sem destino")
                url = str(httpx.URL(url).join(loc))
                continue
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > max_bytes:
                    break
            return bytes(buf).decode(r.encoding or "utf-8", errors="replace")
    raise UnsafeURL("redirecionamentos demais")
