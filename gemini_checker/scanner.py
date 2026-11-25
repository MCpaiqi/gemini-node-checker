from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import json
import threading
import time
from typing import Callable
from urllib.parse import urlencode, urlsplit

from .core import IsolatedCore, ScanCancelled
from .detection import GEMINI_URL, IP_URL, USER_AGENT, classify_page
from .ip_quality import IPPURE_URL, parse_dns_ipv4, parse_ip_quality
from .models import IPQuality, Node, Result
from .network import NetworkError, NetworkTimeout, RequestCancelled, ResponseTooLarge, fetch


@dataclass(frozen=True)
class ProbeEndpoints:
    gemini: str = GEMINI_URL
    ip: str = IP_URL
    ip_quality: str = IPPURE_URL
    ip_quality_dns: str = "https://dns.google/resolve"


def _get(url, proxy_url, timeout, cancel, max_bytes, connect_ipv4=""):
    options = {"connect_ipv4": connect_ipv4} if connect_ipv4 else {}
    response = fetch(url, proxy_url, timeout, cancel, max_bytes,
                     {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}, **options)
    return response.status, response.url, response.body.decode("utf-8", errors="replace")


def _query_ip_quality(endpoints, proxy_url, timeout, cancel):
    deadline = time.monotonic() + min(timeout, 8)

    def remaining():
        if cancel.is_set():
            raise RequestCancelled()
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise NetworkTimeout()
        return seconds

    connect_ipv4 = ""
    target = urlsplit(endpoints.ip_quality)
    if target.scheme == "https":
        # The upstream node may resolve a CONNECT hostname to IPv6 even with
        # ipv6:false in our local core. Resolve A through the same node and pin
        # the tunnel target; do not use the OS resolver's possible fake-IP.
        dns_url = endpoints.ip_quality_dns + "?" + urlencode({
            "name": target.hostname, "type": "A", "edns_client_subnet": "0.0.0.0/0"})
        code, _, raw_dns = _get(dns_url, proxy_url, remaining(), cancel, 64 * 1024)
        try:
            if code != 200:
                raise ValueError("DNS HTTP error")
            connect_ipv4 = parse_dns_ipv4(raw_dns)
        except (ValueError, TypeError, RecursionError):
            return IPQuality(status="error", detail="IPPure IPv4 地址解析失败；未回退到 IPv6 或本机直连。")

    code, _, raw_quality = _get(endpoints.ip_quality, proxy_url, remaining(), cancel, 64 * 1024,
                                connect_ipv4=connect_ipv4)
    if code == 200:
        return parse_ip_quality(raw_quality)
    reason = "请求过于频繁，请稍后重测" if code == 429 else "查询失败"
    return IPQuality(status="error", detail=f"IPPure HTTP {code}：{reason}。")


def probe_node(node: Node, proxy_url: str, timeout: float, cancel: threading.Event,
               endpoints: ProbeEndpoints = ProbeEndpoints(), check_ip_quality: bool = True) -> Result:
    start = time.monotonic()
    checked = datetime.now().astimezone().isoformat(timespec="seconds")
    status, region, detail, http_status, ipv4 = "error", "", "", 0, ""
    quality = IPQuality()
    if cancel.is_set():
        return Result(node.source, node.name, "cancelled", checked_at=checked)
    try:
        http_status, final_url, body = _get(endpoints.gemini, proxy_url, timeout, cancel, 8 * 1024 * 1024)
        evidence = classify_page(http_status, final_url, body)
        status, region, detail = evidence.status, evidence.region, evidence.detail
    except (ScanCancelled, RequestCancelled):
        status, detail = "cancelled", "已取消。"
    except NetworkTimeout:
        detail = "连接或页面读取超时，可适当提高超时后重测。"
    except NetworkError:
        detail = "代理连接、TLS 或网络请求失败；未回退到电脑当前代理。"
    except ResponseTooLarge:
        status, detail = "unknown", "页面超过 8 MiB 限制，未解析地区。"

    # Each service observes its own destination's exit. Preserve independent
    # results even if another probe failed; never fall back to a direct request.
    try:
        if not cancel.is_set() and status != "cancelled":
            try:
                code, _, raw_ip = _get(endpoints.ip, proxy_url, min(timeout, 8), cancel, 8192)
                if code != 200:
                    raise ValueError("IP query HTTP error")
                ipv4 = str(ipaddress.IPv4Address(json.loads(raw_ip)["ip"]))
            except (NetworkError, NetworkTimeout, ValueError, KeyError, TypeError):
                detail += " 出口 IPv4 查询失败。"
        if check_ip_quality and not cancel.is_set() and status != "cancelled":
            try:
                quality = _query_ip_quality(endpoints, proxy_url, timeout, cancel)
            except NetworkTimeout:
                quality = IPQuality(status="error", detail="IPPure 查询超时。")
            except NetworkError:
                quality = IPQuality(status="error", detail="IPPure 网络查询失败；未回退到电脑当前代理。")
            except ResponseTooLarge:
                quality = IPQuality(status="error", detail="IPPure 响应超过 64 KiB 限制。")
            except (ValueError, TypeError, RecursionError):
                quality = IPQuality(status="error", detail="IPPure 返回格式异常，无法判定 IP 类型或纯净度。")
    except (ScanCancelled, RequestCancelled):
        status, detail = "cancelled", "已取消。"
    if cancel.is_set():
        status, detail = "cancelled", "已取消。"
        quality = IPQuality()
    return Result(node.source, node.name, status, region, ipv4, http_status,
                  round((time.monotonic() - start) * 1000), detail, checked, ip_quality=quality)


def run_scan(nodes: list[Node], core_path: str, cancel: threading.Event,
             on_result: Callable[[Result], None], workers: int = 3, timeout: float = 20,
             on_log: Callable[[str], None] = lambda message: None,
             endpoints: ProbeEndpoints = ProbeEndpoints(), check_ip_quality: bool = True) -> None:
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
                        pending[pool.submit(probe_node, node, core.proxy_url(node), timeout, cancel,
                                            endpoints, check_ip_quality)] = node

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
