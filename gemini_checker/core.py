import copy
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import yaml

from .models import Node


class CoreError(RuntimeError):
    pass


class ScanCancelled(Exception):
    pass


def discover_core() -> str:
    executable = Path(sys.executable).resolve()
    roots = [executable.parent, *executable.parents[:3], Path(__file__).resolve().parent.parent]
    names = (
        "mihomo.exe", "verge-mihomo.exe", "mihomo", "mihomo-alpha",
        "verge-mihomo", "verge-mihomo-alpha", "clash-meta",
        "clash-darwin-arm64", "clash-darwin-amd64",
    )
    candidates = [root / sub / name for root in roots for sub in ("", "bin") for name in names]
    for name in ("mihomo", "verge-mihomo"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for apps_root in (Path("/Applications"), Path.home() / "Applications"):
        if apps_root.is_dir():
            for bundle in apps_root.glob("*.app"):
                for relative_dir in (
                    Path("Contents/MacOS"),
                    Path("Contents/Resources"),
                    Path("Contents/Resources/resources"),
                ):
                    candidates.extend(bundle / relative_dir / name for name in names)
    candidates.extend([
        Path.home() / ".local/bin/mihomo",
        Path.home() / ".local/bin/verge-mihomo",
        Path("/opt/homebrew/bin/mihomo"),
        Path("/usr/local/bin/mihomo"),
        Path("/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo"),
        Path("/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo-alpha"),
        Path.home() / "Applications/Clash Verge.app/Contents/MacOS/verge-mihomo",
        Path.home() / "Applications/Clash Verge.app/Contents/MacOS/verge-mihomo-alpha",
        Path(r"D:\clash-verge\Clash Verge\verge-mihomo.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Clash Verge/verge-mihomo.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Clash Verge/verge-mihomo.exe",
    ])
    return next((str(path.resolve()) for path in candidates if path.is_file()), "")


class IsolatedCore:
    """Own only our temporary process; never edit system proxy or existing Clash."""

    def __init__(self, executable: str, nodes: list[Node], cancel: threading.Event):
        self.executable = str(Path(executable).resolve())
        self.nodes, self.cancel = nodes, cancel
        self.process = None
        self.workdir = ""
        self.ports: dict[str, int] = {}
        self._temp = None
        self._lock = threading.Lock()
        self._password = secrets.token_hex(16)

    def __enter__(self):
        if not Path(self.executable).is_file():
            raise CoreError("找不到 Mihomo 内核，请选择 mihomo 或 verge-mihomo 可执行文件。")
        if self.cancel.is_set():
            raise ScanCancelled()
        self._temp = tempfile.TemporaryDirectory(prefix="gemini-node-checker-")
        self.workdir = self._temp.name
        reservations = []
        try:
            proxies, listeners = [], []
            for index, node in enumerate(self.nodes):
                sock = socket.socket()
                sock.bind(("127.0.0.1", 0))
                reservations.append(sock)
                port = sock.getsockname()[1]
                self.ports[node.node_id] = port
                name = f"probe-{index:04d}"
                config = copy.deepcopy(node.config)
                config["name"] = name
                proxies.append(config)
                listeners.append({"name": f"listener-{index:04d}", "type": "http", "listen": "127.0.0.1",
                                  "port": port, "proxy": name,
                                  "users": [{"username": "probe", "password": self._password}]})
            config = {
                "mode": "rule", "log-level": "silent", "ipv6": False,
                "allow-lan": False, "mixed-port": 0, "external-controller": "",
                "profile": {"store-selected": False, "store-fake-ip": False},
                "dns": {"enable": True, "ipv6": False, "enhanced-mode": "redir-host",
                        "default-nameserver": ["223.5.5.5", "1.1.1.1"],
                        "nameserver": ["https://223.5.5.5/dns-query", "https://1.1.1.1/dns-query"]},
                "listeners": listeners, "proxies": proxies, "rules": ["MATCH,REJECT"],
            }
            config_path = Path(self.workdir) / "config.yaml"
            config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
            if os.name != "nt":
                config_path.chmod(0o600)
            for sock in reservations:
                sock.close()
            reservations.clear()
            self.process = subprocess.Popen(
                [self.executable, "-d", self.workdir, "-f", str(config_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=self.workdir, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            pending = set(self.ports.values())
            deadline = time.monotonic() + 15
            while pending:
                if self.cancel.is_set():
                    raise ScanCancelled()
                if self.process.poll() is not None:
                    raise CoreError("Mihomo 启动失败：内核可能过旧，或订阅含不支持的节点配置。请使用新版 Mihomo。")
                for port in list(pending):
                    with socket.socket() as sock:
                        sock.settimeout(0.05)
                        if sock.connect_ex(("127.0.0.1", port)) == 0:
                            pending.remove(port)
                if time.monotonic() > deadline:
                    raise CoreError("Mihomo 监听启动超时，可能有端口冲突或内核不支持独立监听。")
                if pending:
                    self.cancel.wait(0.05)
            return self
        except BaseException:
            self.stop()
            if self._temp:
                self._temp.cleanup()
            raise
        finally:
            for sock in reservations:
                sock.close()

    def proxy_url(self, node: Node) -> str:
        return f"http://probe:{self._password}@127.0.0.1:{self.ports[node.node_id]}"

    def stop(self):
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)

    def __exit__(self, *args):
        self.stop()
        if self._temp:
            self._temp.cleanup()
