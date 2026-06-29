import asyncio
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import utils
from src.http_clients import async_http
from src.proxy import ProxyDetector


def test_hash_helpers_preserve_md5_and_add_sha256(tmp_path):
    file_path = tmp_path / "payload.bin"
    file_path.write_bytes(b"abc")

    assert utils.check_md5(file_path) == hashlib.md5(b"abc").hexdigest()
    assert utils.check_sha256(file_path) == hashlib.sha256(b"abc").hexdigest()


@pytest.mark.parametrize(
    ("proxy", "scheme", "expected"),
    [
        ("http://user:pass@example.com:8080", "http", ("example.com", "8080")),
        ("localhost:3128", "http", ("localhost", "3128")),
        ("https://proxy.example.com", "https", ("proxy.example.com", "443")),
    ],
)
def test_parse_proxy_url_handles_common_env_formats(proxy, scheme, expected):
    assert ProxyDetector._parse_proxy_url(proxy, scheme) == expected


def test_async_req_accepts_legacy_and_corrected_encoding(monkeypatch):
    class Response:
        url = "http://example.test"
        cookies = {}

        def __init__(self):
            self.encoding = "utf-8"

        @property
        def text(self):
            return b"caf\xe9".decode(self.encoding)

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, url, headers, follow_redirects):
            return Response()

    monkeypatch.setattr(async_http.httpx, "AsyncClient", Client)

    corrected = asyncio.run(async_http.async_req("http://example.test", content_coding="latin-1"))
    legacy = asyncio.run(async_http.async_req("http://example.test", content_conding="latin-1"))

    assert corrected == "café"
    assert legacy == "café"

    with pytest.raises(TypeError):
        asyncio.run(async_http.async_req("http://example.test", unexpected=True))
