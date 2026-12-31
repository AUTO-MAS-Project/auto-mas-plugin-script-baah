import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest
from app.config.core.manager import ConfigManager
from app.core.background_tasks import BackgroundTaskRegistry
from auto_mas_core import PluginError
from auto_mas_core.host.config import config_manager

from baah_adapter import discovery
from baah_adapter.config import BAAHConfig


def _installation(root: Path, *, architecture: int = 0x8664) -> Path:
    (root / "DATA/assets/BUTTON").mkdir(parents=True)
    (root / "DATA/CONFIGS").mkdir(parents=True)
    (root / "DATA/CONFIGS/LICENSE").touch()
    executable = root / "BAAH.exe"
    image = bytearray(70)
    image[:2] = b"MZ"
    image[60:64] = (64).to_bytes(4, "little")
    image[64:68] = b"PE\0\0"
    image[68:70] = architecture.to_bytes(2, "little")
    executable.write_bytes(image)
    return executable.resolve()


def test_collect_uses_only_actual_local_baah_layout(tmp_path):
    first = _installation(tmp_path / "first")
    second = _installation(tmp_path / "second")
    arm = _installation(tmp_path / "arm", architecture=0xAA64)
    broken = _installation(tmp_path / "broken")
    (broken.parent / "DATA/CONFIGS/LICENSE").unlink()
    invalid_pe = _installation(tmp_path / "invalid-pe")
    invalid_pe.write_bytes(b"not PE")
    unrelated = first.parent / "other.exe"
    unrelated.write_bytes(first.read_bytes())
    assert discovery.collect_installations(
        [
            str(first),
            f'"{first}"',
            str(second),
            str(arm),
            str(broken),
            str(invalid_pe),
            str(unrelated),
            str(tmp_path / "missing/BAAH.exe"),
            "relative/BAAH.exe",
        ]
    ) == (first, second)


def test_running_only_reads_matched_exe_not_arguments(tmp_path, monkeypatch):
    first = _installation(tmp_path / "first")
    unrelated = SimpleNamespace(
        info={"name": "other.exe"}, exe=Mock(side_effect=AssertionError)
    )
    target = SimpleNamespace(
        info={"name": "baah.EXE"}, exe=Mock(return_value=str(first))
    )
    missing = SimpleNamespace(
        info={"name": "BAAH.exe"}, exe=Mock(side_effect=psutil.NoSuchProcess(42))
    )
    inaccessible = SimpleNamespace(
        info={"name": "BAAH.exe"}, exe=Mock(side_effect=psutil.AccessDenied(43))
    )
    processes = Mock(return_value=[unrelated, target, missing, inaccessible])
    monkeypatch.setattr(psutil, "process_iter", processes)
    assert discovery._running_targets() == [str(first)]
    processes.assert_called_once_with(["name"], ad_value=None)
    unrelated.exe.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shortcut contract")
def test_actual_shortcuts_read_only_known_names(tmp_path):
    import pythoncom
    import win32com.client

    # Create actual links before adding the synthetic PE fixture. WSH cannot
    # save a shortcut to our intentionally minimal (non-runnable) PE header.
    first = tmp_path / "first/BAAH.exe"
    second = tmp_path / "second/BAAH.exe"
    directory = tmp_path / "shortcuts"
    directory.mkdir()
    pythoncom.CoInitialize()
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        try:
            for name, target in (
                ("BAAH.lnk", first),
                ("BAAH - Shortcut.lnk", first),
                ("Unrelated.lnk", second),
            ):
                shortcut = shell.CreateShortcut(str(directory / name))
                shortcut.TargetPath = str(target)
                shortcut.Save()
                del shortcut
            _installation(first.parent)
            _installation(second.parent)
            targets = discovery._shortcut_targets_in(shell, [directory])
        finally:
            del shell
    finally:
        pythoncom.CoUninitialize()
    assert discovery.collect_installations(targets) == (first,)


@pytest.mark.asyncio
async def test_public_trigger_autofills_and_persists_only_empty_path(
    tmp_path, monkeypatch
):
    path = _installation(tmp_path / "BAAH")
    monkeypatch.setattr(discovery, "discover_installations", lambda: (path,))
    store = tmp_path / "script.yaml"
    script = BAAHConfig.build(file=store)
    await script.activate()
    hints = {field["field"]: field for field in script.ui.hints["script"]}
    assert hints["baah_path"]["path_kind"] == "file"
    assert hints["baah_path"]["action_ref"] == "script.find_installation"
    background = BackgroundTaskRegistry()
    manager = ConfigManager()
    manager.initialize_triggers(background, max_running=1)
    try:
        uid = manager.submit_trigger(
            script, group="script", field="find_installation", value=True
        )
        assert await background.get_group("config-triggers").drain(10)
        assert background.public_result(uid).state == "succeeded"
        assert script.script.baah_path == path
        await config_manager.flush()
        config_manager.unregister_root(script)
        loaded = BAAHConfig.build(file=store)
        await loaded.activate()
        assert loaded.script.baah_path == path
        config_manager.unregister_root(loaded)
    finally:
        await manager.shutdown_triggers()


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["none", "many", "many_empty", "existing"])
async def test_trigger_preserves_existing_path_or_ambiguity(
    tmp_path, monkeypatch, case
):
    first = _installation(tmp_path / "first")
    second = _installation(tmp_path / "second")
    manual = _installation(tmp_path / "manual")
    choices = {
        "none": (),
        "many": (first, second),
        "many_empty": (first, second),
        "existing": (first,),
    }[case]
    monkeypatch.setattr(discovery, "discover_installations", lambda: choices)
    old = None if case == "many_empty" else manual
    script = BAAHConfig.build(script={"baah_path": old})
    await script.activate()
    with pytest.raises(PluginError, match="手动选择"):
        await script._find_installation()
    assert script.script.baah_path == old


@pytest.mark.asyncio
async def test_same_path_noop_and_manual_picker_remains(tmp_path, monkeypatch):
    first = _installation(tmp_path / "first")
    manual = _installation(tmp_path / "manual")
    monkeypatch.setattr(discovery, "discover_installations", lambda: (first,))
    script = BAAHConfig.build(script={"baah_path": first})
    await script.activate()
    await script._find_installation()
    assert script.script.baah_path == first
    script.script.baah_path = manual
    await script.commit()
    assert script.script.baah_path == manual
