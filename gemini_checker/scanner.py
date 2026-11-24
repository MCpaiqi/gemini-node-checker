from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import json
import threading
import time
from typing import Callable

from .core import IsolatedCore, ScanCancelled
from .detection import GEMINI_URL, IP_URL, USER_AGENT, classify_page
from .models import Node, Result
from .network import NetworkError, NetworkTimeout, RequestCancelled, ResponseTooLarge, fetch


@dataclass(frozen=True)
class ProbeEndpoints:
    gemini: str = GEMINI_URL
    ip: str = IP_URL


def _get(url, proxy_url, timeout, cancel, max_bytes):
    response = fetch(url, proxy_url, timeout, cancel, max_bytes,
                     {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    return response.status, response.url, response.body.decode("utf-8", errors="replace")


def probe_node(node: Node, proxy_url: str, timeout: float, cancel: threading.Event,
               endpoints: ProbeEndpoints = ProbeEndpoints()) -> Result:
    start = time.monotonic()
    checked = datetime.now().astimezone().isoformat(timespec="seconds")
    status, region, detail, http_status, ipv4 = "error", "", "", 0, ""
    if cancel.is_set():
        return Result(node.source, node.name, "cancelled", checked_at=checked)
    try:
        http_status, final_url, body = _get(endpoints.gemini, proxy_url, timeout, cancel, 8 * 1024 * 1024)
        evidence = classify_page(http_status, final_url, body)
        status, region, detail = evidence.status, evidence.region, evidence.detail
        if not cancel.is_set():
            try:
                code, _, raw_ip = _get(endpoints.ip, proxy_url, min(timeout, 8), cancel, 8192)
                if code == 200:
                    ipv4 = str(ipaddress.IPv4Address(json.loads(raw_ip)["ip"]))
            except (NetworkError, NetworkTimeout, ValueError, KeyError, TypeError):
                detail += " 出口 IPv4 查询失败。"
    except (ScanCancelled, RequestCancelled):
        status, detail = "cancelled", "已取消。"
    except NetworkTimeout:
        detail = "连接或页面读取超时，可适当提高超时后重测。"
    except NetworkError:
        detail = "代理连接、TLS 或网络请求失败；未回退到电脑当前代理。"
    except ResponseTooLarge:
        status, detail = "unknown", "页面超过 8 MiB 限制，未解析地区。"
    return Result(node.source, node.name, status, region, ipv4, http_status,
                  round((time.monotonic() - start) * 1000), detail, checked)


def run_scan(nodes: list[Node], core_path: str, cancel: threading.Event,
             on_result: Callable[[Result], None], workers: int = 3, timeout: float = 20,
             on_log: Callable[[str], None] = lambda message: None,
             endpoints: ProbeEndpoints = ProbeEndpoints()) -> None:
    if not nodes or cancel.is_set():
        return
    workers = max(1, min(int(workers), 10))
    timeout = max(3, min(float(timeout), 120))
    try:
        with IsolatedCore(core_path, nodes, cancel) as core:
            on_log("独立内核已启动，所有检测请求固定到各自节点。")
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="gemini-probe") as pool:
                iterator = iter(nodes)
                pending = {}

                def submit_one():
                    node = next(iterator, None)
                    if node is not None:
                        pending[pool.submit(probe_node, node, core.proxy_url(node), timeout, cancel, endpoints)] = node

                for _ in range(workers):
                    submit_one()
                while pending:
                    if cancel.is_set():
                        core.stop()
                        for future in pending:
                            future.cancel()
                        break
                    done, _ = wait(pending, timeout=0.15, return_when=FIRST_COMPLETED)
                    for future in done:
                        pending.pop(future)
                        result = future.result()
                        if not cancel.is_set():
                            on_result(result)
                        if not cancel.is_set():
                            submit_one()
    except ScanCancelled:
        pass
