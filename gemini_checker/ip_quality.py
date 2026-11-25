"""Parse IPPure caller-IP information without guessing missing classifications."""
import ipaddress
import json

from .models import IPQuality

IPPURE_URL = "https://my.ippure.com/v1/info"


def parse_dns_ipv4(raw: str) -> str:
    """Select a public A record, excluding fake-IP/private/IPv6 answers."""
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("Status") != 0:
        raise ValueError("IPv4 DNS lookup failed")
    answers = data.get("Answer")
    if not isinstance(answers, list):
        raise ValueError("IPv4 DNS lookup has no answers")
    for answer in answers:
        if not isinstance(answer, dict) or answer.get("type") != 1 or not isinstance(answer.get("data"), str):
            continue
        try:
            address = ipaddress.IPv4Address(answer["data"])
        except ValueError:
            continue
        if address.is_global:
            return str(address)
    raise ValueError("IPv4 DNS lookup has no public A record")


def parse_ip_quality(raw: str) -> IPQuality:
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("ip"), str):
        raise ValueError("IPPure response has no IP address")
    address = ipaddress.ip_address(data["ip"])
    score = data.get("fraudScore")
    if type(score) not in (int, float) or not 0 <= score <= 100 or address.version == 6:
        score = None
    residential = data.get("isResidential")
    broadcast = data.get("isBroadcast")
    residential = residential if type(residential) is bool else None
    broadcast = broadcast if type(broadcast) is bool else None
    missing = []
    if score is None:
        missing.append("IPv6 暂无 IPPure 风险评分" if address.version == 6 else "风险分缺失或无效")
    if residential is None:
        missing.append("IP 类型未知")
    if broadcast is None:
        missing.append("原生 / 广播属性未知")

    def text(key):
        value = data.get(key)
        return value.strip()[:256] if isinstance(value, str) else ""

    asn = data.get("asn")
    return IPQuality(
        status="partial" if missing else "ok", ip=str(address), fraud_score=score,
        is_residential=residential, is_broadcast=broadcast,
        country=text("country"), country_code=text("countryCode"),
        region=text("region"), city=text("city"),
        asn=asn if type(asn) is int and asn >= 0 else None,
        organization=text("asOrganization"),
        detail="IPPure：" + "；".join(missing) + "。" if missing else "",
    )
