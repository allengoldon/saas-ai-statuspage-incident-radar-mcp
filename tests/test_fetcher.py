"""Unit tests for DNS-pinned SSRF allowlist, 32 MiB bounded read, and graceful errors."""

from __future__ import annotations

import gzip
import io
import json
import unittest
import urllib.error
from email.message import Message

from src.fetcher import (
    EndpointBlockedError,
    FetchError,
    HttpNotFoundError,
    RateLimitError,
    SafeStatuspageFetcher,
    SSRFBlockedError,
    _decode_bounded_response,
    validate_and_resolve_statuspage_url,
)


class _FakeResponse:
    def __init__(self, url: str, body: bytes, status: int = 200, headers: dict | None = None):
        self._url = url
        self._stream = io.BytesIO(body)
        self.status = status
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def geturl(self) -> str:
        return self._url

    def read(self, n: int = -1) -> bytes:
        return self._stream.read(n)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class _FakeOpener:
    def __init__(self, handler):
        self._handler = handler

    def open(self, req, timeout: float = 10.0):
        return self._handler(req, timeout)


class FetcherSecurityTests(unittest.TestCase):
    @staticmethod
    def _public_dns(_host: str, _port: int):
        return ["104.18.10.20"]

    def test_curated_and_validated_custom_statuspage_urls_pass(self) -> None:
        for url in (
            "https://www.githubstatus.com/api/v2/summary.json",
            "https://www.cloudflarestatus.com/api/v2/incidents.json",
            "https://status.openai.com/api/v2/summary.json",
            "https://status.claude.com/api/v2/summary.json",
        ):
            cleaned, host, ips = validate_and_resolve_statuspage_url(
                url, allow_custom_hosts=False, resolve_dns=True, dns_resolver=self._public_dns
            )
            self.assertEqual(cleaned, url)
            self.assertEqual(ips, ["104.18.10.20"])
            self.assertIn(".", host)

        # Custom host passes when allow_custom_hosts=True and path is Statuspage v2 JSON
        cleaned, host, ips = validate_and_resolve_statuspage_url(
            "https://status.example-saas.com/api/v2/summary.json",
            allow_custom_hosts=True,
            resolve_dns=True,
            dns_resolver=self._public_dns,
        )
        self.assertEqual(host, "status.example-saas.com")
        self.assertEqual(ips, ["104.18.10.20"])

        # Custom host blocked when allow_custom_hosts=False (strict presets only)
        with self.assertRaises(SSRFBlockedError):
            validate_and_resolve_statuspage_url(
                "https://status.example-saas.com/api/v2/summary.json",
                allow_custom_hosts=False,
                resolve_dns=True,
                dns_resolver=self._public_dns,
            )

    def test_ssrf_blocks_bad_schemes_paths_ports_and_private_ips(self) -> None:
        blocked_urls = [
            "http://www.githubstatus.com/api/v2/summary.json",
            "https://www.githubstatus.com/admin/secret",
            "https://www.githubstatus.com/api/v2/summary.json?redirect=http://127.0.0.1",
            "https://127.0.0.1/api/v2/summary.json",
            "https://169.254.169.254/api/v2/summary.json",
            "https://0x7f000001/api/v2/summary.json",
            "https://2130706433/api/v2/summary.json",
            "https://localhost/api/v2/summary.json",
            "https://metadata.google.internal/api/v2/summary.json",
            "https://internal.local/api/v2/summary.json",
            "https://user:pass@www.githubstatus.com/api/v2/summary.json",
            "https://www.githubstatus.com:8443/api/v2/summary.json",
        ]
        for bad in blocked_urls:
            with self.assertRaises(SSRFBlockedError, msg=f"Should block {bad}"):
                validate_and_resolve_statuspage_url(
                    bad, allow_custom_hosts=True, resolve_dns=True, dns_resolver=self._public_dns
                )

        # DNS resolving to private/loopback/IMDS/CGNAT/link-local IP must be blocked
        for private_ip in ("127.0.0.1", "10.0.0.5", "100.64.0.1", "169.254.169.254", "::1", "fe80::1"):
            with self.assertRaises(SSRFBlockedError):
                validate_and_resolve_statuspage_url(
                    "https://status.example-saas.com/api/v2/summary.json",
                    allow_custom_hosts=True,
                    resolve_dns=True,
                    dns_resolver=lambda _h, _p, ip=private_ip: [ip],
                )

    def test_internal_redirect_target_blocked(self) -> None:
        fetcher = SafeStatuspageFetcher(
            dns_resolver=self._public_dns,
            sleep_fn=lambda _s: None,
            opener_factory=lambda: _FakeOpener(
                lambda _req, _t: _FakeResponse(
                    "https://169.254.169.254/latest/meta-data/",
                    json.dumps({"page": {}, "status": {}}).encode("utf-8"),
                )
            ),
        )
        with self.assertRaises(SSRFBlockedError):
            fetcher.get_json("https://www.githubstatus.com/api/v2/summary.json")

    def test_bounded_32mib_read_and_gzip_bomb_protection(self) -> None:
        oversized = b'{"page": "' + b"a" * 2048 + b'"}'
        fetcher = SafeStatuspageFetcher(
            max_response_bytes=1024,
            dns_resolver=self._public_dns,
            sleep_fn=lambda _s: None,
            opener_factory=lambda: _FakeOpener(
                lambda req, _t: _FakeResponse(req.full_url, oversized)
            ),
        )
        with self.assertRaises(FetchError):
            fetcher.get_json("https://www.githubstatus.com/api/v2/summary.json")

        bomb = gzip.compress(b"x" * 20_000)
        with self.assertRaises(FetchError):
            _decode_bounded_response(bomb, "gzip", max_bytes=2048)

    def test_unavailable_http_403_404_429_handling_without_bypass(self) -> None:
        def _err_handler(code: int):
            def _open(req, _t):
                raise urllib.error.HTTPError(
                    req.full_url, code, f"HTTP {code}", Message(), None
                )
            return _open

        fetcher_403 = SafeStatuspageFetcher(
            max_retries=0,
            dns_resolver=self._public_dns,
            sleep_fn=lambda _s: None,
            opener_factory=lambda: _FakeOpener(_err_handler(403)),
        )
        with self.assertRaises(EndpointBlockedError):
            fetcher_403.get_json("https://status.example-saas.com/api/v2/summary.json")

        fetcher_404 = SafeStatuspageFetcher(
            max_retries=0,
            dns_resolver=self._public_dns,
            sleep_fn=lambda _s: None,
            opener_factory=lambda: _FakeOpener(_err_handler(404)),
        )
        with self.assertRaises(HttpNotFoundError):
            fetcher_404.get_json("https://status.example-saas.com/api/v2/summary.json")

        fetcher_429 = SafeStatuspageFetcher(
            max_retries=0,
            dns_resolver=self._public_dns,
            sleep_fn=lambda _s: None,
            opener_factory=lambda: _FakeOpener(_err_handler(429)),
        )
        with self.assertRaises(RateLimitError):
            fetcher_429.get_json("https://status.example-saas.com/api/v2/summary.json")


if __name__ == "__main__":
    unittest.main()
