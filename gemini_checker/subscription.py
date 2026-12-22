import copy
import re
import uuid
from urllib.parse import urlparse

import yaml

from .models import Node
from .network import NetworkError, NetworkTimeout, RequestCancelled, ResponseTooLarge, fetch

MAX_SUBSCRIPTION_BYTES = 5 * 1024 * 1024
SUBSCRIPTION_USER_AGENT = "clash.meta/1.18.0"


class SubscriptionError(ValueError):
    pass


def parse_subscription(text: str, source: str) -> list[Node]:
    if len(text.encode("utf-8")) > MAX_SUBSCRIPTION_BYTES:
        raise SubscriptionError("订阅文件超过 5 MiB 限制。")
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, RecursionError):
        raise SubscriptionError("无法解析 YAML；请使用 Clash / Mihomo 格式订阅。") from None
    if not isinstance(data, dict) or not isinstance(data.get("proxies"), list):
        raise SubscriptionError("需要含 proxies 列表的 Clash / Mihomo YAML；不支持 Base64、URI 列表或只有 proxy-providers 的配置。")
    if len(data["proxies"]) > 2000:
        raise SubscriptionError("单份订阅超过 2000 个节点限制。")
    nodes = []
    metadata = re.compile(r"^(?:剩余流量|套餐到期|到期时间|流量重置|距离下次重置|订阅到期)\s*[:：]")
    for entry in data["proxies"]:
        if not isinstance(entry, dict):
            raise SubscriptionError("proxies 列表中含有无效节点。")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise SubscriptionError("有节点缺少名称。")
        if metadata.match(name.strip()):
            continue
        kind, server, port = entry.get("type"), entry.get("server"), entry.get("port")
        if not isinstance(kind, str) or not isinstance(server, str) or not server:
            raise SubscriptionError("有节点缺少 type / server；仅支持实际代理节点。")
        if isinstance(port, bool) or not isinstance(port, (int, str)) or not str(port).isdigit() or not 1 <= int(port) <= 65535:
            raise SubscriptionError("有节点端口无效。")
        if entry.get("dialer-proxy"):
            raise SubscriptionError("暂不支持含 dialer-proxy 的链式节点，请使用独立节点订阅。")
        try:
            config = copy.deepcopy(entry)
        except RecursionError:
            raise SubscriptionError("节点配置嵌套过深。") from None
        config["port"] = int(port)
        nodes.append(Node(uuid.uuid4().hex, name.strip(), source, config))
    return nodes


def filter_nodes(nodes: list[Node], pattern: str) -> list[Node]:
    if not pattern.strip():
        return nodes
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:
        raise ValueError("节点筛选表达式无效，例如可填 TW|台湾。") from None
    return [node for node in nodes if regex.search(node.name)]


def download_subscription(url: str, proxy: str = "", timeout: float = 25, cancel=None) -> str:
    if urlparse(url).scheme not in {"http", "https"}:
        raise SubscriptionError("订阅链接必须以 http:// 或 https:// 开头。")
    if proxy and urlparse(proxy).scheme not in {"http", "https"}:
        raise SubscriptionError("下载代理格式无效，例如 http://127.0.0.1:7897。")
    try:
        response = fetch(url.strip(), proxy, total_timeout=60, idle_timeout=timeout, cancel=cancel,
                         max_bytes=MAX_SUBSCRIPTION_BYTES, headers={"User-Agent": SUBSCRIPTION_USER_AGENT})
        if not 200 <= response.status < 300:
            raise SubscriptionError(f"订阅下载返回 HTTP {response.status}，请检查链接是否有效。")
        return response.body.decode("utf-8-sig")
    except RequestCancelled:
        raise SubscriptionError("已取消订阅下载。") from None
    except ResponseTooLarge:
        raise SubscriptionError("订阅文件超过 5 MiB 限制。") from None
    except NetworkTimeout:
        raise SubscriptionError("订阅下载超时，请检查网络和下载代理。") from None
    except SubscriptionError:
        raise
    except (NetworkError, UnicodeError, ValueError):
        # Network exceptions can contain full URLs with subscription tokens.
        raise SubscriptionError("订阅下载失败：检查链接、网络与下载代理。请勿把含令牌的链接贴到公开日志。") from None
