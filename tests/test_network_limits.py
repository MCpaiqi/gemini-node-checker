from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time

import pytest


@contextmanager
def trickle_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            try:
                for _ in range(100):
                    self.wfile.write(b"x")
                    self.wfile.flush()
                    time.sleep(0.03)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()


def test_page_deadline_interrupts_continuous_slow_stream():
    from gemini_checker.models import Node
    from gemini_checker.scanner import ProbeEndpoints, probe_node
    with trickle_server() as url:
        started = time.monotonic()
        result = probe_node(Node("test", "test", "test", {}), "", 0.25, threading.Event(), ProbeEndpoints(url, url))
        assert time.monotonic() - started < 1.2
        assert result.status == "error"


def test_subscription_cancellation_interrupts_slow_stream():
    from gemini_checker.subscription import download_subscription, SubscriptionError
    cancel = threading.Event()
    with trickle_server() as url:
        timer = threading.Timer(0.25, cancel.set)
        timer.start()
        started = time.monotonic()
        with pytest.raises(SubscriptionError):
            download_subscription(url, cancel=cancel)
        elapsed = time.monotonic() - started
        timer.cancel()
        assert elapsed < 1.2
