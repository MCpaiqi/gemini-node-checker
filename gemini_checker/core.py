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


CORE_ENV_VARS = (
    "GEMINI_NODE_CHECKER_CORE",
    "MIHOMO_CORE",
    "CLASH_CORE",
    "CLASH_META_CORE",
    "CLASH_VERGE_CORE",
)

WINDOWS_CORE_EXECUTABLE_NAMES = (
    "mihomo.exe",
    "mihomo-alpha.exe",
    "verge-mihomo.exe",
    "verge-mihomo-alpha.exe",
    "clash-meta.exe",
    "Clash.Meta.exe",
    "clash-meta-windows-amd64.exe",
    "clash-meta-windows-arm64.exe",
    "clash.exe",
    "clash-win64.exe",
    "clash-windows-amd64.exe",
    "clash-windows-arm64.exe",
    "FlClashCore.exe",
)

POSIX_CORE_EXECUTABLE_NAMES = (
    "mihomo",
    "mihomo-alpha",
    "verge-mihomo",
    "verge-mihomo-alpha",
    "clash-meta",
    "clash",
    "clash-darwin-arm64",
    "clash-darwin-amd64",
)

CORE_EXECUTABLE_NAMES = (
    WINDOWS_CORE_EXECUTABLE_NAMES + POSIX_CORE_EXECUTABLE_NAMES
    if os.name == "nt"
    else POSIX_CORE_EXECUTABLE_NAMES + WINDOWS_CORE_EXECUTABLE_NAMES
)

_WINDOWS_APP_SUBDIRS = (
    Path(""),
    Path("bin"),
    Path("sidecar"),
    Path("resources"),
    Path("resources/bin"),
    Path("resources/sidecar"),
    Path("resources/app.asar.unpacked/bin"),
    Path("resources/app.asar.unpacked/resources/sidecar"),
    Path("resources/static/files/win"),
    Path("resources/static/files/win/x64"),
    Path("resources/static/files/win/amd64"),
    Path("resources/static/files/win/arm64"),
)

_CLASH_KEYWORDS = ("clash", "mihomo", "verge", "nyanpasu", "flclash")


def _platform_executable_names() -> tuple[str, ...]:
    return WINDOWS_CORE_EXECUTABLE_NAMES if os.name == "nt" else POSIX_CORE_EXECUTABLE_NAMES


def _environment_candidates() -> list[Path]:
    paths: list[Path] = []
    names = _platform_executable_names()
    for variable in CORE_ENV_VARS:
        value = os.environ.get(variable, "").strip().strip('"')
        if not value:
            continue
        candidate = Path(value).expanduser()
        if candidate.is_dir():
            paths.extend(candidate / name for name in names)
        else:
            paths.append(candidate)
    return paths


def _expand_windows_app_dir(app_dir: Path) -> list[Path]:
    return [app_dir / sub for sub in _WINDOWS_APP_SUBDIRS]


def _windows_registry_install_dirs() -> list[Path]:
    """Read Windows Uninstall registry entries for Clash/Mihomo clients without scanning disks."""
    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError:
        return []

    roots = (
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    directories: list[Path] = []
    for hive, subkey_path in roots:
        try:
            with winreg.OpenKey(hive, subkey_path) as key:
                count = winreg.QueryInfoKey(key)[0]
                for idx in range(count):
                    try:
                        name = winreg.EnumKey(key, idx)
                        with winreg.OpenKey(key, name) as item:
                            display_name = ""
                            install_loc = ""
                            display_icon = ""
                            for field in ("DisplayName", "InstallLocation", "DisplayIcon"):
                                try:
                                    val, _ = winreg.QueryValueEx(item, field)
                                    if isinstance(val, str):
                                        if field == "DisplayName":
                                            display_name = val
                                        elif field == "InstallLocation":
                                            install_loc = val
                                        else:
                                            display_icon = val
                                except OSError:
                                    pass
                            haystack = f"{name} {display_name} {install_loc} {display_icon}".lower()
                            if not any(kw in haystack for kw in _CLASH_KEYWORDS):
                                continue
                            if install_loc.strip():
                                directories.extend(_expand_windows_app_dir(Path(install_loc.strip().strip('"'))))
                            if display_icon.strip():
                                icon_path = display_icon.split(",")[0].strip().strip('"')
                                if icon_path:
                                    directories.extend(_expand_windows_app_dir(Path(icon_path).parent))
                    except OSError:
                        continue
        except OSError:
            continue
    return directories


def _windows_install_directories() -> list[Path]:
    """Return common Clash/Mihomo installation directories without a disk scan."""
    roots: list[Path] = []
    for variable in ("LOCALAPPDATA", "APPDATA", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "USERPROFILE"):
        value = os.environ.get(variable, "").strip()
        if value:
            root = Path(value)
            roots.extend((root, root / "Programs"))

    app_names = (
        "Clash Verge",
        "Clash Verge Rev",
        "clash-verge-rev",
        "Mihomo Party",
        "mihomo-party",
        "Clash Party",
        "clash-party",
        "Clash Nyanpasu",
        "clash-nyanpasu",
        "FlClash",
        "flclash",
        "Clash for Windows",
        "Clash",
        "Mihomo",
        "mihomo",
    )
    directories: list[Path] = []
    user_profile = os.environ.get("USERPROFILE", "").strip()
    if user_profile:
        scoop = Path(user_profile) / "scoop"
        directories.extend((
            scoop / "shims",
            scoop / "apps" / "mihomo" / "current",
            scoop / "apps" / "clash-verge-rev" / "current",
            scoop / "apps" / "clash-nyanpasu" / "current",
        ))
    program_data = os.environ.get("ProgramData", "").strip()
    if program_data:
        directories.append(Path(program_data) / "chocolatey" / "bin")

    for root in roots:
        for app_name in app_names:
            directories.extend(_expand_windows_app_dir(root / app_name))
        try:
            for child in root.iterdir():
                if child.is_dir() and any(kw in child.name.lower() for kw in _CLASH_KEYWORDS):
                    directories.extend(_expand_windows_app_dir(child))
        except OSError:
            pass

    directories.extend(_windows_registry_install_dirs())
    directories.extend((
        Path("D:/clash-verge/Clash Verge"),
        Path("D:/Clash Verge"),
        Path("C:/clash-verge/Clash Verge"),
    ))
    return directories


def _core_candidates() -> list[Path]:
    executable = Path(sys.executable).resolve()
    names = _platform_executable_names()
    roots = [executable.parent, *executable.parents[:3], Path(__file__).resolve().parent.parent, Path.cwd()]
    candidates = _environment_candidates()
    for root in roots:
        candidates.extend(root / sub / name for sub in ("", "bin") for name in names)
    for name in names:
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for directory in _windows_install_directories():
        candidates.extend(directory / name for name in WINDOWS_CORE_EXECUTABLE_NAMES)
    for apps_root in (Path("/Applications"), Path.home() / "Applications"):
        if apps_root.is_dir():
            for bundle in apps_root.glob("*.app"):
                for relative_dir in (
                    Path("Contents/MacOS"),
                    Path("Contents/Resources"),
                    Path("Contents/Resources/resources"),
                ):
                    candidates.extend(bundle / relative_dir / name for name in POSIX_CORE_EXECUTABLE_NAMES)
    candidates.extend((
        Path.home() / ".local/bin/mihomo",
        Path.home() / ".local/bin/verge-mihomo",
        Path("/opt/homebrew/bin/mihomo"),
        Path("/usr/local/bin/mihomo"),
        Path("/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo"),
        Path("/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo-alpha"),
        Path.home() / "Applications/Clash Verge.app/Contents/MacOS/verge-mihomo",
        Path.home() / "Applications/Clash Verge.app/Contents/MacOS/verge-mihomo-alpha",
    ))
    return candidates


def discover_core() -> str:
    seen: set[str] = set()
    for path in _core_candidates():
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        try:
            if path.is_file():
                return str(path.resolve())
        except OSError:
            continue
    return ""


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
