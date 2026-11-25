"""Bounded asynchronous I/O behind a small synchronous API for worker threads."""
import asyncio
from dataclasses import dataclass
import ipaddress
import ssl

import certifi
import httpx


class NetworkError(RuntimeError):
    pass


class NetworkTimeout(TimeoutError):
    pass


class RequestCancelled(Exception):
    pass


class ResponseTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class Response:
    status: int
    url: str
    body: bytes


class _PinnedHostnameContext(ssl.SSLContext):
    """Verify the original HTTPS name while CONNECT targets a numeric IPv4.

    httpcore's HTTP proxy tunnel uses the CONNECT target for TLS, ignoring the
    sni_hostname request extension. Keep certificate and hostname verification
    enabled and supply the logical hostname to the actual TLS handshake.
    """

    def __new__(cls, hostname):
        return super().__new__(cls, ssl.PROTOCOL_TLS_CLIENT)

    def __init__(self, hostname):
        self._hostname = hostname
        self.load_verify_locations(cafile=certifi.where())

    def wrap_bio(self, incoming, outgoing, server_side=False, server_hostname=None, session=None):
        return super().wrap_bio(incoming, outgoing, server_side=server_side,
                                server_hostname=self._hostname, session=session)


def fetch(url, proxy="", total_timeout=20, cancel=None, max_bytes=8 * 1024 * 1024,
          headers=None, idle_timeout=None, connect_ipv4=""):
    async def run():
        if cancel is not None and cancel.is_set():
            raise RequestCancelled()

        async def read():
            timeout = idle_timeout or total_timeout
            request_url, request_headers, verify = url, headers, True
            if connect_ipv4:
                logical_url = httpx.URL(url)
                if logical_url.scheme != "https" or not logical_url.host:
                    raise ValueError("IPv4-pinned requests require HTTPS")
                address = str(ipaddress.IPv4Address(connect_ipv4))
                request_url = logical_url.copy_with(host=address)
                request_headers = httpx.Headers(headers)
                request_headers["Host"] = logical_url.netloc.decode("ascii")
                verify = _PinnedHostnameContext(logical_url.host)
            async with httpx.AsyncClient(proxy=proxy or None, trust_env=False, follow_redirects=not connect_ipv4,
                                         timeout=httpx.Timeout(timeout, connect=min(8, timeout)),
                                         headers=request_headers, verify=verify) as client:
                async with client.stream("GET", request_url) as response:
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise ResponseTooLarge()
                    return Response(response.status_code, str(url if connect_ipv4 else response.url), bytes(body))

        async def watch_cancel():
            while cancel is None or not cancel.is_set():
                await asyncio.sleep(0.05)

        request = asyncio.create_task(read())
        watcher = asyncio.create_task(watch_cancel())
        tasks = {request, watcher}
        try:
            done, _ = await asyncio.wait(tasks, timeout=total_timeout, return_when=asyncio.FIRST_COMPLETED)
            if cancel is not None and cancel.is_set():
                raise RequestCancelled()
            if request not in done:
                raise NetworkTimeout()
            return request.result()
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    try:
        return asyncio.run(run())
    except httpx.TimeoutException:
        raise NetworkTimeout() from None
    except (httpx.HTTPError, ImportError):
        raise NetworkError() from None
