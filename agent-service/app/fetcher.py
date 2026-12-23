"""Download a public page as text. Search results are untrusted, so private addresses are refused."""
import io
import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

MAX_BYTES = 15_000_000
MAX_CHARS = 400_000
MAX_SECONDS = 12  # for one page, download and reading together


class FetchError(RuntimeError):
    pass


def check_public(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Only http and https links are fetched")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except OSError as e:
        raise FetchError(f"Host not found: {parts.hostname}") from e
    if any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise FetchError("Address is not public")


def fetch_text(url: str) -> str:
    until = time.monotonic() + MAX_SECONDS
    with httpx.Client(timeout=6, follow_redirects=False, headers={"User-Agent": "corporate-law-agent/1.0"}) as client:
        for _ in range(5):
            check_public(url)
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                r.raise_for_status()
                body = bytearray()
                for part in r.iter_bytes():
                    body += part
                    if len(body) > MAX_BYTES:
                        raise FetchError("Page is too large")
                    if time.monotonic() > until:
                        raise FetchError("Page took too long to download")
                return to_text(bytes(body), r.headers.get("content-type", ""), until)
    raise FetchError("Too many redirects")


def to_text(body: bytes, content_type: str, until: float) -> str:
    if "pdf" in content_type or body[:5] == b"%PDF-":
        parts = []
        for page in PdfReader(io.BytesIO(body)).pages:
            if time.monotonic() > until:  # a long PDF is read as far as time allows
                break
            parts.append(page.extract_text() or "")
        text = "\n".join(parts)
    else:
        soup = BeautifulSoup(body, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "noscript"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
    if len(text.strip()) < 100:
        raise FetchError("Page has no readable text")
    return text[:MAX_CHARS]
