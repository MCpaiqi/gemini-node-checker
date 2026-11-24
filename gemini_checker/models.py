from dataclasses import dataclass, field
from typing import Any


STATUS_LABELS = {
    "candidate": "非 CHN 候选（未验证对话）",
    "chn": "CHN",
    "unknown": "未知地区",
    "page_error": "页面受限 / HTTP 异常",
    "error": "连接失败",
    "cancelled": "已取消",
}


@dataclass(frozen=True)
class Node:
    node_id: str
    name: str
    source: str
    config: dict[str, Any] = field(repr=False)


@dataclass(frozen=True)
class PageEvidence:
    status: str
    region: str = ""
    detail: str = ""
    conversation_verified: bool = False


@dataclass(frozen=True)
class Result:
    source: str
    name: str
    status: str
    region: str = ""
    exit_ipv4: str = ""
    http_status: int = 0
    elapsed_ms: int = 0
    detail: str = ""
    checked_at: str = ""
    conversation_verified: bool = False

    @property
    def label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)
