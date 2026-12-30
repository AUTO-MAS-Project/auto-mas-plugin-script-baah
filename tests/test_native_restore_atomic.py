"""Actual Windows native restore rollback through the host restore service."""

import ctypes
import os
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

import pytest
from auto_mas_core import Config, ConfigCollection
from auto_mas_core.host.utils_common_config.restore import (
    RestoreContext,
    build_restore_service,
)

from baah_adapter.adapter import BAAHAdapter
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.tools.backup_archive import get_native_backup_dir
from baah_adapter.tools.config_manager import CONFIG_DIR_NAME, SOFTWARE_CONFIG_RELATIVE


@contextmanager
def share_read_only(path: Path, scope: Path):
    """Permit archive reads while denying write/delete through another handle."""
    assert path.resolve().is_relative_to(scope.resolve())
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    try:
        assert path.read_bytes()
        with pytest.raises(PermissionError):
            with path.open("r+b"):
                pass
        yield
    finally:
        assert close(handle)


async def fixture(
    tmp_path, monkeypatch, original_name, missing, archived_software=True
):
    profile = tmp_path / "mas"
    profile.mkdir()
    monkeypatch.chdir(profile)
    install = tmp_path / "baah"
    install.mkdir()
    exe = install / "BAAH.exe"
    exe.touch()
    native = install / CONFIG_DIR_NAME
    native.mkdir()
    original = native / f"{original_name}.json"
    current = native / "Current.json"
    software = install / SOFTWARE_CONFIG_RELATIVE
    software.parent.mkdir(parents=True)
    aold = b'{"profile":"archived-account"}\r\n'
    sold = b'{"SAVE_LOG_TO_FILE":false,"other":"archived-software"}\r\n'
    anow = b'{"profile":"current-account"}\r\n'
    snow = b'{"SAVE_LOG_TO_FILE":true,"other":"current-software"}\r\n'
    original.write_bytes(aold)
    if archived_software:
        software.write_bytes(sold)
    (software.parent / "UnrelatedSoftware.json").write_bytes(
        b'{"preserve":"software neighbor"}'
    )
    unrelated = native / "Unrelated.json"
    unrelated.write_bytes(b'{"unrelated":true}')
    scripts = ConfigCollection.build([BAAHConfig])
    await scripts.activate()
    script_id = scripts.add(BAAHConfig, payload={"Script": {"BAAHPath": str(exe)}})
    await scripts.commit()
    script = scripts[script_id]
    user_id = script.users.add(
        BAAHUserConfig, payload={"Info": {"ConfigName": original_name}}
    )
    await script.users.commit()
    user = script.users[user_id]
    service = build_restore_service(
        RestoreContext(
            config=Config,
            script_config=script,
            script_id=str(script_id),
            user_id=str(user_id),
        ),
        list(BAAHAdapter.decl.restore_pools),
    )
    snapshot = await service.ensure("native")
    assert snapshot["created"]
    source_dir = get_native_backup_dir(native, str(user_id), snapshot["time"])
    assert source_dir is not None
    before_source = {
        p.relative_to(source_dir).as_posix(): p.read_bytes()
        for p in source_dir.rglob("*")
        if p.is_file()
    }
    original.write_bytes(b'{"profile":"original-edited-after-archive"}')
    if not missing:
        current.write_bytes(anow)
    software.write_bytes(snow)
    user.info.config_name = "Current"
    await user.commit()
    return (
        profile,
        original,
        current,
        software,
        unrelated,
        aold,
        sold,
        anow,
        snow,
        user,
        service,
        snapshot,
        source_dir,
        before_source,
    )


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.name != "nt", reason="Windows sharing violation requires Windows"
)
@pytest.mark.parametrize(
    "original_name,locked,missing",
    [
        ("A_archive", "software", False),
        ("Z_archive", "account", False),
        ("A_archive", "software", True),
        ("software_config", "software", False),
    ],
)
async def test_failed_native_restore_is_atomic(
    tmp_path, monkeypatch, original_name, locked, missing
):
    (
        _,
        original,
        current,
        software,
        unrelated,
        _,
        _,
        anow,
        snow,
        user,
        service,
        snapshot,
        source_dir,
        before_source,
    ) = await fixture(tmp_path, monkeypatch, original_name, missing)
    target = software if locked == "software" else current
    with share_read_only(target, tmp_path):
        with pytest.raises(OSError):
            await service.restore("native", snapshot["time"])
    actual_account = current.read_bytes() if current.is_file() else None
    actual_software = software.read_bytes()
    print(
        "NATIVE RESTORE LOCK",
        original_name,
        locked,
        missing,
        "account unchanged",
        actual_account == (None if missing else anow),
        "software unchanged",
        actual_software == snow,
    )
    assert original.read_bytes() == b'{"profile":"original-edited-after-archive"}'
    assert unrelated.read_bytes() == b'{"unrelated":true}'
    assert (
        software.parent / "UnrelatedSoftware.json"
    ).read_bytes() == b'{"preserve":"software neighbor"}'
    assert not list(current.parent.glob(".mas-restore-*"))
    assert not list(software.parent.glob(".mas-restore-*"))
    assert user.info.config_name == "Current"
    assert {
        p.relative_to(source_dir).as_posix(): p.read_bytes()
        for p in source_dir.rglob("*")
        if p.is_file()
    } == before_source
    assert (actual_account, actual_software) == (None if missing else anow, snow)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "missing,archived_software", [(False, True), (True, True), (False, False)]
)
async def test_successful_native_restore_preserves_binding_and_bytes(
    tmp_path, monkeypatch, missing, archived_software
):
    (
        _,
        original,
        current,
        software,
        unrelated,
        aold,
        sold,
        _,
        snow,
        user,
        service,
        snapshot,
        source_dir,
        before_source,
    ) = await fixture(tmp_path, monkeypatch, "A_archive", missing, archived_software)
    await service.restore("native", snapshot["time"])
    assert current.read_bytes() == aold
    assert software.read_bytes() == (sold if archived_software else snow)
    assert original.read_bytes() == b'{"profile":"original-edited-after-archive"}'
    assert unrelated.read_bytes() == b'{"unrelated":true}'
    assert (
        software.parent / "UnrelatedSoftware.json"
    ).read_bytes() == b'{"preserve":"software neighbor"}'
    assert not list(current.parent.glob(".mas-restore-*"))
    assert not list(software.parent.glob(".mas-restore-*"))
    assert user.info.config_name == "Current"
    assert {
        p.relative_to(source_dir).as_posix(): p.read_bytes()
        for p in source_dir.rglob("*")
        if p.is_file()
    } == before_source
