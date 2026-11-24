"""Bounded asynchronous I/O behind a small synchronous API for worker threads."""
import asyncio
from dataclasses import dataclass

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


def fetch(url, proxy="", total_timeout=20, cancel=None, max_bytes=8 * 1024 * 1024,
          headers=None, idle_timeout=None):
    async def run():
        if cancel is not None and cancel.is_set():
            raise RequestCancelled()

        async def read():
            timeout = idle_timeout or total_timeout
            async with httpx.AsyncClient(proxy=proxy or None, trust_env=False, follow_redirects=True,
                                         timeout=httpx.Timeout(timeout, connect=min(8, timeout)),
                                         headers=headers) as client:
                async with client.stream("GET", url) as response:
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise ResponseTooLarge()
                    return Response(response.status_code, str(response.url), bytes(body))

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
