import json
import os
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


@contextmanager
def fake_upstream(region, ip):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_CONNECT(self):
            # Mihomo opens a TCP tunnel even for a plain HTTP destination.
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            if "ippure" in self.path or "ippure" in self.headers.get("Host", ""):
                payload = json.dumps({"ip": ip, "fraudScore": 0 if region == "TWN" else 75,
                                      "isResidential": region == "TWN", "isBroadcast": region != "TWN"}).encode()
            elif "ipify" in self.path or "ipify" in self.headers.get("Host", ""):
                payload = json.dumps({"ip": ip}).encode()
            else:
                payload = f'<title>Google Gemini</title>,2,1,200,"{region}"'.encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.fixture
def core_path():
    from gemini_checker.core import discover_core
    path = discover_core()
    if not path:
        pytest.skip("Mihomo is not installed")
    return path


@pytest.mark.integration
def test_actual_core_routes_each_listener_to_its_assigned_node_and_cleans_up(core_path):
    from gemini_checker.models import Node
    from gemini_checker.core import IsolatedCore
    from gemini_checker.scanner import ProbeEndpoints, probe_node

    with fake_upstream("TWN", "203.0.113.10") as port1, fake_upstream("CHN", "203.0.113.20") as port2:
        nodes = [Node(str(i), "Same Name", "测试订阅", {"type": "http", "server": "127.0.0.1", "port": port})
                 for i, port in enumerate([port1, port2])]
        endpoints = ProbeEndpoints("http://gemini.google.com/app", "http://api.ipify.org/?format=json",
                                   "http://my.ippure.com/v1/info")
        with IsolatedCore(core_path, nodes, threading.Event()) as core:
            process, temp_path = core.process, Path(core.workdir)
            ports = list(core.ports.values())
            results = [probe_node(node, core.proxy_url(node), 5, threading.Event(), endpoints) for node in nodes]
            assert [(r.status, r.region, r.exit_ipv4) for r in results] == [
                ("candidate", "TWN", "203.0.113.10"), ("chn", "CHN", "203.0.113.20")]
            assert [(r.ip_quality.ip, r.ip_quality.fraud_score, r.ip_quality.is_residential,
                     r.ip_quality.is_broadcast) for r in results] == [
                         ("203.0.113.10", 0, True, False), ("203.0.113.20", 75, False, True)]
            assert process.poll() is None
        assert process.poll() is not None
        assert not temp_path.exists()
        for port in ports:
            with socket.socket() as sock:
                assert sock.connect_ex(("127.0.0.1", port)) != 0


@pytest.mark.integration
def test_cancel_after_first_result_stops_scan_and_owned_core(core_path):
    from gemini_checker.models import Node
    from gemini_checker.scanner import ProbeEndpoints, run_scan
    cancel, results = threading.Event(), []
    with fake_upstream("TWN", "203.0.113.10") as port:
        nodes = [Node(str(i), f"Node {i}", "测试订阅", {"type": "http", "server": "127.0.0.1", "port": port}) for i in range(12)]

        def on_result(result):
            results.append(result)
            cancel.set()

        run_scan(nodes, core_path, cancel, on_result, workers=1,
                 endpoints=ProbeEndpoints("http://gemini.google.com/app", "http://api.ipify.org/",
                                           "http://my.ippure.com/v1/info"))
        assert results
        assert len(results) < len(nodes)


def test_report_does_not_include_node_secrets_and_neutralizes_csv_formula(tmp_path):
    from gemini_checker.models import Result
    from gemini_checker.report import export_csv, export_json
    result = Result("订阅1", "=HYPERLINK(\"evil\")", "candidate", "TWN", "203.0.113.1")
    csv_path, json_path = tmp_path / "result.csv", tmp_path / "result.json"
    export_csv(csv_path, [result])
    export_json(json_path, [result])
    assert "'=HYPERLINK" in csv_path.read_text(encoding="utf-8-sig")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["results"][0]["region"] == "TWN"
    assert data["results"][0]["conversation_verified"] is False
    assert "config" not in data["results"][0]
    assert "subscription_url" not in data["results"][0]


def test_bad_download_never_echoes_secret_url(monkeypatch):
    from gemini_checker.network import NetworkError
    from gemini_checker.subscription import download_subscription, SubscriptionError

    def fail(*args, **kwargs):
        raise NetworkError("https://sub.example/PRIVATE_TOKEN")

    monkeypatch.setattr("gemini_checker.subscription.fetch", fail)
    with pytest.raises(SubscriptionError) as caught:
        download_subscription("https://sub.example/PRIVATE_TOKEN")
    assert "PRIVATE_TOKEN" not in str(caught.value)
