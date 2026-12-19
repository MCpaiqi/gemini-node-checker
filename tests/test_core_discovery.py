from pathlib import Path


def _set_isolated_environment(monkeypatch, tmp_path):
    """Keep discovery tests independent of a developer's installed cores."""
    monkeypatch.setattr("gemini_checker.core.sys.executable", str(tmp_path / "app.exe"))
    monkeypatch.setattr("gemini_checker.core.Path.cwd", lambda: tmp_path / "cwd")
    monkeypatch.setattr("gemini_checker.core._windows_registry_install_dirs", lambda: [])
    for variable in (
        "GEMINI_NODE_CHECKER_CORE",
        "MIHOMO_CORE",
        "CLASH_CORE",
        "CLASH_META_CORE",
        "CLASH_VERGE_CORE",
        "LOCALAPPDATA",
        "APPDATA",
        "ProgramFiles",
        "ProgramFiles(x86)",
        "ProgramData",
        "USERPROFILE",
        "PATH",
    ):
        monkeypatch.delenv(variable, raising=False)


def test_discover_core_finds_clash_meta_next_to_windows_executable(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    core = tmp_path / "clash-meta.exe"
    core.write_bytes(b"test core")

    assert discover_core() == str(core.resolve())


def test_discover_core_honors_explicit_environment_override(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    core = tmp_path / "custom-clash.exe"
    core.write_bytes(b"test core")
    monkeypatch.setenv("CLASH_CORE", f'"{core}"')

    assert discover_core() == str(core.resolve())


def test_discover_core_honors_environment_directory_override(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    core_dir = tmp_path / "my-cores"
    core_dir.mkdir()
    core = core_dir / "mihomo.exe"
    core.write_bytes(b"test core")
    monkeypatch.setenv("MIHOMO_CORE", str(core_dir))

    assert discover_core() == str(core.resolve())


def test_discover_core_finds_clash_verge_rev_mihomo(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    local_app_data = tmp_path / "LocalAppData"
    core = (
        local_app_data
        / "Programs"
        / "Clash Verge Rev"
        / "resources"
        / "app.asar.unpacked"
        / "bin"
        / "mihomo.exe"
    )
    core.parent.mkdir(parents=True)
    core.write_bytes(b"test core")
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    assert discover_core() == str(core.resolve())


def test_discover_core_finds_mihomo_party_sidecar(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    program_files = tmp_path / "ProgramFiles"
    core = program_files / "Mihomo Party" / "resources" / "sidecar" / "mihomo.exe"
    core.parent.mkdir(parents=True)
    core.write_bytes(b"test core")
    monkeypatch.setenv("ProgramFiles", str(program_files))

    assert discover_core() == str(core.resolve())


def test_discover_core_finds_flclash_core(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    local_app_data = tmp_path / "LocalAppData"
    core = local_app_data / "Programs" / "FlClash" / "FlClashCore.exe"
    core.parent.mkdir(parents=True)
    core.write_bytes(b"test core")
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    assert discover_core() == str(core.resolve())


def test_discover_core_finds_scoop_shim(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    user_profile = tmp_path / "User"
    core = user_profile / "scoop" / "shims" / "mihomo.exe"
    core.parent.mkdir(parents=True)
    core.write_bytes(b"test core")
    monkeypatch.setenv("USERPROFILE", str(user_profile))

    assert discover_core() == str(core.resolve())


def test_discover_core_uses_registry_install_location(monkeypatch, tmp_path):
    from gemini_checker.core import discover_core

    _set_isolated_environment(monkeypatch, tmp_path)
    custom_install = tmp_path / "CustomDrive" / "Clash Verge"
    core = custom_install / "verge-mihomo.exe"
    core.parent.mkdir(parents=True)
    core.write_bytes(b"test core")
    monkeypatch.setattr("gemini_checker.core._windows_registry_install_dirs", lambda: [custom_install])

    assert discover_core() == str(core.resolve())
