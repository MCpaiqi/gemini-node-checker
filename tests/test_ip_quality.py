import csv
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest


def quality_payload(**overrides):
    data = {
        "ip": "203.0.113.10", "asn": 13335, "asOrganization": "Example ISP",
        "country": "United States", "countryCode": "US", "region": "California",
        "regionCode": "CA", "city": "Los Angeles", "timezone": "America/Los_Angeles",
        "longitude": "-118.24368", "latitude": "34.05223", "postalCode": "90012",
        "fraudScore": 75, "isResidential": False, "isBroadcast": False,
        "userAgent": "Mozilla/5.0",
    }
    data.update(overrides)
    return data


def test_quality_preserves_score_zero_and_both_type_flags():
    from gemini_checker.ip_quality import parse_ip_quality
    result = parse_ip_quality(json.dumps(quality_payload(fraudScore=0, isResidential=True)))
    assert result.status == "ok"
    assert result.ip == "203.0.113.10"
    assert result.fraud_score == 0
    assert result.type_label == "住宅 IP"
    assert result.native_label == "原生 IP"
    assert result.score_label == "0 / 100"
    assert (result.asn, result.organization, result.country_code) == (13335, "Example ISP", "US")


def test_quality_maps_broadcast_and_datacenter_flags():
    from gemini_checker.ip_quality import parse_ip_quality
    result = parse_ip_quality(json.dumps(quality_payload(isBroadcast=True)))
    assert result.type_label == "机房 IP"
    assert result.native_label == "广播 IP"
    assert result.fraud_score == 75


@pytest.mark.parametrize("score", [None, True, False, -1, 101, "0", [], {}, float("nan"), float("inf")])
def test_invalid_scores_stay_unknown_instead_of_looking_clean(score):
    from gemini_checker.ip_quality import parse_ip_quality
    result = parse_ip_quality(json.dumps(quality_payload(fraudScore=score)))
    assert result.fraud_score is None
    assert result.score_label == "未知"
    assert result.status == "partial"


def test_missing_or_non_boolean_flags_are_unknown_not_datacenter_or_native():
    from gemini_checker.ip_quality import parse_ip_quality
    result = parse_ip_quality(json.dumps({"ip": "203.0.113.10", "isResidential": "false", "isBroadcast": 0}))
    assert result.is_residential is None
    assert result.is_broadcast is None
    assert result.type_label == "未知类型"
    assert result.native_label == "属性未知"
    assert result.status == "partial"


@pytest.mark.parametrize("payload", ["not json", "null", "[]", '{"error":"rate limited"}', '{"ip":123}', '{"ip":"invalid"}'])
def test_non_info_responses_are_rejected(payload):
    from gemini_checker.ip_quality import parse_ip_quality
    with pytest.raises(ValueError):
        parse_ip_quality(payload)


def test_ipv6_keeps_type_information_but_never_claims_a_risk_score():
    from gemini_checker.ip_quality import parse_ip_quality
    result = parse_ip_quality(json.dumps(quality_payload(ip="2001:db8::1", fraudScore=0)))
    assert result.ip == "2001:db8::1"
    assert result.fraud_score is None
    assert result.status == "partial"
    assert "IPv6" in result.detail


@contextmanager
def probe_proxy(quality_status=200, quality_body=None, gemini_status=200, cancel=None,
                disconnect_gemini=False, ip_status=200):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            host = urlsplit(self.path).hostname
            requests.append(host)
            if host == "my.ippure.com":
                status = quality_status
                payload = quality_body if quality_body is not None else json.dumps(quality_payload())
                if cancel is not None:
                    cancel.set()
            elif host == "api.ipify.org":
                status, payload = ip_status, '{"ip":"203.0.113.20"}'
            else:
                if disconnect_gemini:
                    self.close_connection = True
                    return
                status, payload = gemini_status, '<title>Google Gemini</title>,2,1,200,"TWN"'
            body = payload.encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def probe(proxy, cancel=None, **kwargs):
    from gemini_checker.models import Node
    from gemini_checker.scanner import ProbeEndpoints, probe_node
    endpoints = ProbeEndpoints("http://gemini.google.com/app", "http://api.ipify.org/", "http://my.ippure.com/v1/info")
    return probe_node(Node("one", "Node", "S1", {}), proxy, 2, cancel or threading.Event(), endpoints, **kwargs)


def test_quality_query_uses_node_proxy_and_keeps_its_exit_separate():
    with probe_proxy() as (proxy, requests):
        result = probe(proxy)
    assert result.status == "candidate"
    assert result.exit_ipv4 == "203.0.113.20"
    assert result.ip_quality.ip == "203.0.113.10"
    assert result.ip_quality.fraud_score == 75
    assert requests == ["gemini.google.com", "api.ipify.org", "my.ippure.com"]


@pytest.mark.parametrize(("status", "body"), [(429, "rate limited"), (503, "unavailable"), (200, "not json"), (200, "x" * 70000)],
                         ids=["rate-limit", "service-error", "invalid-json", "oversized"])
def test_quality_failure_preserves_gemini_and_ipify_results(status, body):
    with probe_proxy(quality_status=status, quality_body=body) as (proxy, _):
        result = probe(proxy)
    assert (result.status, result.region, result.exit_ipv4) == ("candidate", "TWN", "203.0.113.20")
    assert result.ip_quality.status == "error"
    assert result.ip_quality.fraud_score is None
    assert result.ip_quality.detail
    assert "IPPure" in result.ip_quality.detail


@pytest.mark.parametrize("disconnect", [False, True])
def test_gemini_failure_still_checks_ip_quality(disconnect):
    with probe_proxy(gemini_status=403, disconnect_gemini=disconnect) as (proxy, _):
        result = probe(proxy)
    assert result.status == ("error" if disconnect else "page_error")
    assert result.ip_quality.status == "ok"
    assert result.ip_quality.fraud_score == 75
    assert result.exit_ipv4 == "203.0.113.20"


def test_ipify_failure_still_checks_quality():
    with probe_proxy(ip_status=503) as (proxy, _):
        result = probe(proxy)
    assert result.status == "candidate"
    assert result.exit_ipv4 == ""
    assert result.ip_quality.ip == "203.0.113.10"


def test_disabled_quality_does_not_call_ippure():
    with probe_proxy() as (proxy, requests):
        result = probe(proxy, check_ip_quality=False)
    assert result.status == "candidate"
    assert result.ip_quality.status == "not_checked"
    assert "my.ippure.com" not in requests


def test_cancellation_during_quality_query_returns_cancelled():
    cancel = threading.Event()
    with probe_proxy(cancel=cancel) as (proxy, _):
        result = probe(proxy, cancel=cancel)
    assert result.status == "cancelled"
    assert result.ip_quality.fraud_score is None


def test_reports_preserve_zero_unknown_and_escape_quality_metadata(tmp_path):
    from gemini_checker.ip_quality import parse_ip_quality
    from gemini_checker.models import Result
    from gemini_checker.report import export_csv, export_json
    quality = parse_ip_quality(json.dumps(quality_payload(fraudScore=0, asOrganization="=EVIL()")))
    rows = [Result("S1", "One", "candidate", ip_quality=quality), Result("S1", "Two", "error")]
    csv_path, json_path = tmp_path / "r.csv", tmp_path / "r.json"
    export_csv(csv_path, rows)
    export_json(json_path, rows)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        report = list(csv.DictReader(stream))
    assert report[0]["IPPure风险分(越低越纯净)"] == "0"
    assert report[0]["IPPure机构"] == "'=EVIL()"
    assert report[1]["IPPure风险分(越低越纯净)"] == ""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["results"][0]["ip_quality"]["fraud_score"] == 0
    assert data["results"][1]["ip_quality"]["fraud_score"] is None


def test_dual_stack_node_queries_ipv4_api_instead_of_returning_unknown(monkeypatch):
    from gemini_checker.network import Response
    from gemini_checker.scanner import probe_node
    from gemini_checker.models import Node
    calls = []

    def upstream(url, proxy, total_timeout, cancel, max_bytes, headers, connect_ipv4=""):
        calls.append((url, proxy, total_timeout, connect_ipv4))
        if "dns.google" in url:
            payload = {"Status": 0, "Answer": [{"type": 1, "data": "104.21.79.4"}]}
        elif "ippure" in url:
            # Reproduce the actual provider: a domain CONNECT takes IPv6 and
            # has no type/score; a numeric IPv4 CONNECT returns full info.
            payload = (quality_payload(ip="59.125.75.115", fraudScore=44, isResidential=True)
                       if connect_ipv4 == "104.21.79.4" else {"ip": "2001:db8::1"})
        elif "ipify" in url:
            payload = {"ip": "59.125.75.115"}
        else:
            return Response(200, url, b',2,1,200,"TWN"')
        return Response(200, url, json.dumps(payload).encode())

    monkeypatch.setattr("gemini_checker.scanner.fetch", upstream)
    result = probe_node(Node("one", "Node", "S1", {}), "http://node-proxy:1234", 20, threading.Event())
    assert result.ip_quality.status == "ok"
    assert result.ip_quality.ip == "59.125.75.115"
    assert result.ip_quality.fraud_score == 44
    assert result.ip_quality.is_residential is True
    assert result.ip_quality.is_broadcast is False
    assert len(calls) == 4
    assert all(call[1] == "http://node-proxy:1234" for call in calls)
    assert "type=A" in calls[2][0]
    assert calls[3][3] == "104.21.79.4"
    assert 0 < calls[3][2] < calls[2][2] <= 8


@pytest.mark.parametrize("dns_body", ['{"Status":2}', '{"Status":0,"Answer":[]}',
                                      '{"Status":0,"Answer":[{"type":1,"data":"198.18.0.1"}]}',
                                      '{"Status":0,"Answer":[{"type":28,"data":"2001:db8::1"}]}'])
def test_ipv4_dns_failure_never_falls_back_to_domain_or_direct_connection(monkeypatch, dns_body):
    from gemini_checker.network import Response
    from gemini_checker.models import Node
    from gemini_checker.scanner import probe_node
    calls = []

    def upstream(url, proxy, total_timeout, cancel, max_bytes, headers, **kwargs):
        calls.append(url)
        if "dns.google" in url:
            return Response(200, url, dns_body.encode())
        if "ipify" in url:
            return Response(200, url, b'{"ip":"59.125.75.115"}')
        if "ippure" in url:
            return Response(200, url, b'{"ip":"2001:db8::1"}')
        return Response(200, url, b',2,1,200,"TWN"')

    monkeypatch.setattr("gemini_checker.scanner.fetch", upstream)
    result = probe_node(Node("one", "Node", "S1", {}), "http://node-proxy:1234", 20, threading.Event())
    assert result.status == "candidate"
    assert result.ip_quality.status == "error"
    assert "IPv4" in result.ip_quality.detail
    assert not any("my.ippure.com/v1/info" in url for url in calls)
