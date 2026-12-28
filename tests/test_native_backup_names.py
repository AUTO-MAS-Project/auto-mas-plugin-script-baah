"""Native BAAH account backup names must not collide with shared configuration."""

import json
import os

import pytest
from auto_mas_core import Config, ConfigCollection
from auto_mas_core.host.utils_common_config import archive
from auto_mas_core.host.utils_common_config.restore import (
    RestoreContext,
    build_restore_service,
)

from baah_adapter.adapter import BAAHAdapter
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.tools.backup_archive import (
    archive_native_backup,
    native_backup_root,
)
from baah_adapter.tools.config_manager import list_config_names

USER_BYTES = b'{"TARGET_IP_PATH":"192.0.2.1","TARGET_PORT":5555,"fixture":"user"}'
GLOBAL_BYTES = b'{"SAVE_LOG_TO_FILE":true,"fixture":"software"}'
ACTIVE_BYTES = b'{"fixture":"active-before-restore"}'
LIVE_GLOBAL_BYTES = b'{"SAVE_LOG_TO_FILE":false,"fixture":"software-before-restore"}'


async def _setup(tmp_path, monkeypatch, name, with_software):
    root = tmp_path / "mas"
    root.mkdir()
    monkeypatch.chdir(root)
    install = tmp_path / "baah"
    install.mkdir()
    exe = install / "BAAH.exe"
    exe.touch()
    native_dir = install / "BAAH_CONFIGS"
    native_dir.mkdir()
    native = native_dir / f"{name}.json"
    native.write_bytes(USER_BYTES)
    software = install / "DATA" / "CONFIGS" / "software_config.json"
    if with_software:
        software.parent.mkdir(parents=True)
        software.write_bytes(GLOBAL_BYTES)
    assert name in list_config_names(native_dir)
    scripts = ConfigCollection.build([BAAHConfig])
    await scripts.activate()
    sid = scripts.add(BAAHConfig, payload={"Script": {"BAAHPath": str(exe)}})
    await scripts.commit()
    script = scripts[sid]
    uid = script.users.add(BAAHUserConfig, payload={"Info": {"ConfigName": name}})
    await script.users.commit()
    user = script.users[uid]
    service = build_restore_service(
        RestoreContext(
            config=Config, script_config=script, script_id=str(sid), user_id=str(uid)
        ),
        list(BAAHAdapter.decl.restore_pools),
    )
    return service, user, uid, native_dir, native, software


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["software_config", "Software_Config", "Daily"])
@pytest.mark.parametrize("with_software", [True, False])
async def test_native_archive_keeps_account_and_software_separate(
    tmp_path, monkeypatch, name, with_software
):
    svc, user, uid, native_dir, original, software = await _setup(
        tmp_path, monkeypatch, name, with_software
    )
    # Windows native case folding is a real filesystem property, not a mock.
    if os.name == "nt":
        alias = original.with_name(original.name.swapcase())
        assert alias.is_file() and alias.samefile(original)

    snap = await svc.ensure("native")
    assert snap["created"]
    ts = snap["time"]
    root = native_backup_root(native_dir, str(uid))
    persisted = {
        rel: path.read_text(encoding="utf-8")
        for rel, path in archive.dir_files(root / ts).items()
    }
    duplicate = await svc.ensure("native")
    preview_error = None
    try:
        preview = await svc.preview("native", ts)
    except ValueError as err:
        preview, preview_error = {}, str(err)

    active = native_dir / "active.json"
    active.write_bytes(ACTIVE_BYTES)
    user.info.config_name = "active"
    await user.commit()
    software.parent.mkdir(parents=True, exist_ok=True)
    software.write_bytes(LIVE_GLOBAL_BYTES)
    restore_error = None
    try:
        await svc.restore("native", ts)
    except ValueError as err:
        restore_error = str(err)
    # Capture the actual historical failure shape before the desired assertions.
    print(
        "EVIDENCE",
        json.dumps(
            {
                "name": name,
                "with_software": with_software,
                "files": persisted,
                "duplicate_created": duplicate["created"],
                "preview_error": preview_error,
                "restore_error": restore_error,
                "active": active.read_text(encoding="utf-8"),
                "software": software.read_text(encoding="utf-8"),
            },
            ensure_ascii=True,
        ),
    )

    conflict = name.casefold() == "software_config"
    account_key = f"BAAH_CONFIGS/{name}.json" if conflict else f"{name}.json"
    expected = {account_key: USER_BYTES.decode()}
    if with_software:
        expected["software_config.json"] = GLOBAL_BYTES.decode()
    assert persisted == expected
    assert not duplicate["created"]
    assert preview_error is None and restore_error is None
    assert {item["path"] for item in preview["files"]} == set(expected)
    assert preview["sections"][0]["rows"][0]["value"] == name
    for rel, value in expected.items():
        assert (await svc.read_backup_file("native", ts, rel))["content"] == value
    with pytest.raises(ValueError):
        await svc.read_backup_file("native", ts, "../outside.json")
    assert active.read_bytes() == USER_BYTES
    assert original.read_bytes() == USER_BYTES
    assert software.read_bytes() == (
        GLOBAL_BYTES if with_software else LIVE_GLOBAL_BYTES
    )
    assert user.info.config_name == "active"
    # Existing restore safety snapshot must still recover the previous current files.
    latest = (await svc.list("native"))[0]["time"]
    assert latest != ts
    await svc.restore("native", latest)
    assert active.read_bytes() == ACTIVE_BYTES
    assert software.read_bytes() == LIVE_GLOBAL_BYTES


@pytest.mark.asyncio
async def test_legacy_unambiguous_flat_backup_still_restores(tmp_path, monkeypatch):
    svc, user, uid, native_dir, active, software = await _setup(
        tmp_path, monkeypatch, "active", True
    )
    root = native_backup_root(native_dir, str(uid))
    # Construct the exact old host-produced, flat archive layout.
    old = archive.archive_files(
        {"Daily.json": USER_BYTES, "software_config.json": GLOBAL_BYTES}, root
    )
    assert old is not None
    active.write_bytes(ACTIVE_BYTES)
    software.write_bytes(LIVE_GLOBAL_BYTES)
    assert {
        item["path"] for item in (await svc.preview("native", old.name))["files"]
    } == {
        "Daily.json",
        "software_config.json",
    }
    assert (await svc.read_backup_file("native", old.name, "Daily.json"))[
        "content"
    ] == USER_BYTES.decode()
    await svc.restore("native", old.name)
    assert active.read_bytes() == USER_BYTES and software.read_bytes() == GLOBAL_BYTES
    assert user.info.config_name == "active"
    assert (old / "Daily.json").read_bytes() == USER_BYTES


@pytest.mark.asyncio
@pytest.mark.parametrize("flat_name", ["software_config.json", "Software_Config.json"])
@pytest.mark.parametrize("old_bytes", [USER_BYTES, GLOBAL_BYTES])
async def test_legacy_collided_flat_backup_refuses_ambiguous_restore(
    tmp_path, monkeypatch, flat_name, old_bytes
):
    svc, _, uid, native_dir, active, software = await _setup(
        tmp_path, monkeypatch, "active", True
    )
    root = native_backup_root(native_dir, str(uid))
    # Old versions could only retain one flat same-name file. Even if it
    # happens to contain account data, the archive has no reliable source role.
    old = archive.archive_files({flat_name: old_bytes}, root)
    assert old is not None
    active.write_bytes(ACTIVE_BYTES)
    software.write_bytes(LIVE_GLOBAL_BYTES)
    with pytest.raises(ValueError, match="旧备份.*同名.*无法区分"):
        await svc.preview("native", old.name)
    with pytest.raises(ValueError, match="旧备份.*同名.*无法区分"):
        await svc.restore("native", old.name)
    assert active.read_bytes() == ACTIVE_BYTES
    assert software.read_bytes() == LIVE_GLOBAL_BYTES
    assert (old / flat_name).read_bytes() == old_bytes
    assert [item["time"] for item in await svc.list("native")] == [old.name]


@pytest.mark.asyncio
async def test_runtime_archive_and_editor_share_collision_layout(tmp_path, monkeypatch):
    svc, _, uid, native_dir, _, _ = await _setup(
        tmp_path, monkeypatch, "software_config", True
    )
    dest = archive_native_backup(native_dir, "software_config", str(uid))
    assert dest is not None
    # The runtime pre-launch archive is visible and identical to editor ensure.
    assert (await svc.ensure("native")) == {"created": False, "time": dest.name}
    assert (
        await svc.read_backup_file(
            "native", dest.name, "BAAH_CONFIGS/software_config.json"
        )
    )["content"] == USER_BYTES.decode()
