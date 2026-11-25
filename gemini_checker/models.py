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
class IPQuality:
    status: str = "not_checked"
    ip: str = ""
    fraud_score: int | float | None = None
    is_residential: bool | None = None
    is_broadcast: bool | None = None
    country: str = ""
    country_code: str = ""
    region: str = ""
    city: str = ""
    asn: int | None = None
    organization: str = ""
    detail: str = ""

    @property
    def type_label(self) -> str:
        if self.is_residential is None:
            return "未知类型"
        return "住宅 IP" if self.is_residential else "机房 IP"

    @property
    def native_label(self) -> str:
        if self.is_broadcast is None:
            return "属性未知"
        return "广播 IP" if self.is_broadcast else "原生 IP"

    @property
    def score_label(self) -> str:
        if self.fraud_score is not None:
            return f"{self.fraud_score:g} / 100"
        if ":" in self.ip:
            return "IPv6 无评分"
        return {"not_checked": "未检测", "error": "查询失败"}.get(self.status, "未知")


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
    ip_quality: IPQuality = field(default_factory=IPQuality)

    @property
    def label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)
