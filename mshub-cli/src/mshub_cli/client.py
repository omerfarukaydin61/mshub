"""Client for the hub HTTP API — mshub-docs/03-contracts.md §4."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx2

from mshub_cli.errors import (
    EXIT_FAILED,
    EXIT_UNREACHABLE,
    EXIT_USAGE,
    HUB_START_HINT,
    CliError,
    from_error_object,
)

# Short requests; if the connection fails, the hub is down.
DEFAULT_TIMEOUT = httpx2.Timeout(30.0, connect=5.0)
# Build + start, result download, log following: no read timeout.
LONG_TIMEOUT = httpx2.Timeout(None, connect=5.0)


def error_from_response(response: httpx2.Response) -> CliError:
    fallback = EXIT_FAILED if response.status_code >= 500 else EXIT_USAGE
    try:
        body = response.json()
    except ValueError:
        text = response.text.strip()[:300]
        return CliError(f"hub HTTP {response.status_code}: {text}", "", fallback)
    return from_error_object(body, fallback)


class HubClient:
    def __init__(self, base_url: str, transport: httpx2.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.http = httpx2.Client(
            base_url=self.base_url, timeout=DEFAULT_TIMEOUT, transport=transport
        )

    def close(self) -> None:
        self.http.close()

    def _unreachable(self, exc: Exception) -> CliError:
        if isinstance(exc, httpx2.TimeoutException):
            return CliError(
                f"the hub did not respond: {self.base_url}", HUB_START_HINT, EXIT_UNREACHABLE
            )
        return CliError(f"cannot reach the hub: {self.base_url}", HUB_START_HINT, EXIT_UNREACHABLE)

    def request(self, method: str, path: str, *, long: bool = False, **kw: Any) -> httpx2.Response:
        try:
            response = self.http.request(
                method, path, timeout=LONG_TIMEOUT if long else DEFAULT_TIMEOUT, **kw
            )
        except httpx2.TransportError as exc:
            raise self._unreachable(exc) from exc
        if response.is_error:
            raise error_from_response(response)
        return response

    def get(self, path: str, **kw: Any) -> Any:
        return self.request("GET", path, **kw).json()

    def post(self, path: str, **kw: Any) -> Any:
        return self.request("POST", path, **kw).json()

    @contextmanager
    def stream(self, method: str, path: str, **kw: Any) -> Iterator[httpx2.Response]:
        try:
            with self.http.stream(method, path, timeout=LONG_TIMEOUT, **kw) as response:
                if response.is_error:
                    response.read()
                    raise error_from_response(response)
                yield response
        except httpx2.TransportError as exc:
            raise self._unreachable(exc) from exc
