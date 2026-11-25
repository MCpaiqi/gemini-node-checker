import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


def test_ipv4_proxy_connect_preserves_original_tls_server_name():
    from gemini_checker.network import fetch, NetworkError
    destinations, server_names = [], []
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.set_servername_callback(lambda _socket, name, _context: server_names.append(name))

    class Handler(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            destinations.append(self.path)
            self.send_response(200)
            self.end_headers()
            # No server certificate is configured: the handshake must fail,
            # but we can observe the real client's CONNECT and TLS ClientHello.
            try:
                server_context.wrap_socket(self.connection, server_side=True)
            except ssl.SSLError:
                pass
            self.close_connection = True

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with pytest.raises(NetworkError):
            fetch("https://my.ippure.test/v1/info", proxy=f"http://127.0.0.1:{server.server_port}",
                  total_timeout=2, connect_ipv4="104.21.79.4")
        assert destinations == ["104.21.79.4:443"]
        assert server_names == ["my.ippure.test"]
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


@pytest.mark.parametrize("hostname,trusted,success", [("my.ippure.test", True, True),
                                                      ("wrong.ippure.test", True, False),
                                                      ("my.ippure.test", False, False)])
def test_pinned_https_verifies_certificate_and_hostname(monkeypatch, hostname, trusted, success):
    from gemini_checker.network import fetch, NetworkError
    fixtures = Path(__file__).parent / "fixtures"
    if trusted:
        monkeypatch.setattr("gemini_checker.network.certifi.where", lambda: str(fixtures / "ippure-test-cert.pem"))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(fixtures / "ippure-test-cert.pem", fixtures / "ippure-test-key.pem")
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            self.send_response(200)
            self.end_headers()
            try:
                with context.wrap_socket(self.connection, server_side=True) as stream:
                    received.append(stream.recv(4096))
                    stream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}')
            except (ssl.SSLError, OSError):
                pass
            self.close_connection = True

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        url = f"https://{hostname}/v1/info"
        kwargs = dict(proxy=f"http://127.0.0.1:{server.server_port}", total_timeout=2, connect_ipv4="104.21.79.4")
        if success:
            response = fetch(url, **kwargs)
            assert response.status == 200
            assert response.url == url
            assert b"Host: my.ippure.test\r\n" in received[0]
        else:
            with pytest.raises(NetworkError):
                fetch(url, **kwargs)
            assert not received
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)
