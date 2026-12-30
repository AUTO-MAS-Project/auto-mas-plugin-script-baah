#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   This file is part of AUTO-MAS.
#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.
#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
#   the GNU Affero General Public License for more details.
#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.
#   Contact: DLmaster_361@163.com
"""BAAH 编辑器原生转换和运行中的宿主账户引用保护。"""

import json
import os
from pathlib import Path

import pytest
import pytest_asyncio
from auto_mas_core import ConfigCollection
from auto_mas_core.host.utils import update_files
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import baah_adapter
from baah_adapter.api import delete_config, get_baah_config_service, router
from baah_adapter.api_service import BAAHConfigService
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.config_schema import (
    SERVER_PRESETS,
    merge_baah_config,
    normalize_baah_config,
)
from baah_adapter.tools.config_manager import MANAGED_USER_VALUES, read_json, write_json


@pytest.mark.skipif(
    "BAAH_EDITOR_SAMPLE" not in os.environ, reason="未提供本地 BAAH 2.5.21 配置样例"
)
def test_native_sample_roundtrip(tmp_path):
    path = Path(os.environ["BAAH_EDITOR_SAMPLE"])
    raw = read_json(path)
    assert raw
    output = tmp_path / "roundtrip.json"
    write_json(output, merge_baah_config(raw, normalize_baah_config(raw)))
    assert read_json(output) == raw


def test_empty_config_defaults():
    doc = normalize_baah_config({})
    assert doc.server_type == "GLOBAL"
    assert doc.event_auto_quest is True
    assert doc.buy_ap_max_price == 30
    assert doc.buy_ap_add_times == 1


def test_contest_priorities():
    defaults = normalize_baah_config({})
    assert (defaults.contest_level_priority, defaults.contest_rank_priority) == (10, 10)
    raw = {"CONTEST_LEVEL_PRIORITY": 0, "CONTEST_RANK_PRIORITY": 10}
    doc = normalize_baah_config(raw)
    assert (doc.contest_level_priority, doc.contest_rank_priority) == (0, 10)
    doc.contest_level_priority = 10
    doc.contest_rank_priority = 0
    out = merge_baah_config(raw, doc)
    assert out["CONTEST_LEVEL_PRIORITY"] == 10
    assert out["CONTEST_RANK_PRIORITY"] == 0
    assert normalize_baah_config(out) == doc


def test_legacy_config():
    raw = {
        "SERVER_TYPE": "STEAM",
        "TASK_ORDER": ["课程表", "每日任务"],
        "TASK_ACTIVATE": [True, False],
        "SHOP_NORMAL": [[1, 2]],
        "TIMETABLE_TASK": [[9, 2, 2]],
        "SPEICAL_EVENT_STATUS": True,
    }
    for key in (
        "SPECIAL_HIGHTEST_LEVEL",
        "WANTED_HIGHEST_LEVEL",
        "EXCHANGE_HIGHEST_LEVEL",
        "NORMAL",
        "HARD",
    ):
        raw[key] = [[[2, -1, -3]], []]
    for key in ("EVENT_QUEST_LEVEL", "ONE_CLICK_RAID"):
        raw[key] = [[[1, 5]]]
    doc = normalize_baah_config(raw)
    assert doc.server_type == "PC_STEAM"
    assert doc.special_event_only and doc.timetable_task == [[2, 9]]
    assert doc.shop_normal.rows == [[True, True, False, False]]
    assert doc.shop_contest.rows == [[False] * 4] * 6
    assert not doc.task_order_group.pipelines[0].tasks[1].enabled
    out = merge_baah_config(raw, doc)
    assert out["SPEICAL_EVENT_STATUS"]
    for key in (
        "SPECIAL_HIGHTEST_LEVEL",
        "WANTED_HIGHEST_LEVEL",
        "EXCHANGE_HIGHEST_LEVEL",
        "NORMAL",
        "HARD",
    ):
        assert out[key] == [[[2, -1, -3, True]], []]
    for key in ("EVENT_QUEST_LEVEL", "ONE_CLICK_RAID"):
        assert out[key] == [[[1, 5, True]]]
    assert out["SHOP_NORMAL"] == [[[1, True], [2, True], [3, False], [4, False]]]
    assert normalize_baah_config(out) == doc


def test_zero_sweeps_and_reverse_stages_roundtrip():
    raw = {
        "NORMAL": [[[1, -1, 0, True]]],
        "HARD": [[[3, -2, 0, False]]],
        "EVENT_QUEST_LEVEL": [[[-1, 0, True]]],
        "ONE_CLICK_RAID": [[[1, 0, True], [7, 0, True]]],
    }
    doc = normalize_baah_config(raw)
    out = merge_baah_config(raw, doc)
    assert {key: out[key] for key in raw} == raw
    assert normalize_baah_config(out) == doc


@pytest.mark.parametrize(
    "server", ["JP", "GLOBAL", "CN", "CN_BILI", "PC_STEAM_EN", "PC_EXE_JP"]
)
def test_legacy_activity_infers_server_without_replacing_paths(server):
    raw = {
        "ACTIVITY_PATH": SERVER_PRESETS[server]["activity_path"],
        "PIC_PATH": "./custom",
    }
    doc = normalize_baah_config(raw)
    assert doc.server_type == server
    doc.cafe_collect = False
    out = merge_baah_config(raw, doc)
    assert out["SERVER_TYPE"] == server
    assert out["CAFE_COLLECT"] is False
    assert out["PIC_PATH"] == raw["PIC_PATH"]
    assert out["ACTIVITY_PATH"] == raw["ACTIVITY_PATH"]


@pytest.mark.parametrize("alias", ["STEAM", "STEAM_EN"])
def test_steam_alias_keeps_custom_paths(alias):
    raw = {"SERVER_TYPE": alias, "PIC_PATH": "custom", "ACTIVITY_PATH": "custom.exe"}
    out = merge_baah_config(raw, normalize_baah_config(raw))
    assert out["SERVER_TYPE"] == "PC_" + alias
    assert out["PIC_PATH"] == raw["PIC_PATH"]
    assert out["ACTIVITY_PATH"] == raw["ACTIVITY_PATH"]


@pytest.mark.parametrize("server", SERVER_PRESETS)
def test_server_changes_and_active_pipeline(server):
    raw = {
        "SERVER_TYPE": "CN" if server != "CN" else "JP",
        "PIC_PATH": "./custom",
        "ACTIVITY_PATH": "custom.exe",
        "RESPOND_Y": 33,
        "TASK_ORDER_GROUP": {
            "ACTIVATE_IND": 1,
            "ALL_PIPELINES": [
                {"TASK_PIPELINE": []},
                {"TASK_PIPELINE": ["制造"], "TASK_ONOFF": [False]},
            ],
        },
        "TASK_ORDER": ["每日任务"],
    }
    doc = normalize_baah_config(raw)
    doc.server_type = server
    out = merge_baah_config(raw, doc)
    for key, value in SERVER_PRESETS[server].items():
        assert out[key.upper()] == value
    assert out["TASK_ORDER"] == ["制造"] and out["TASK_ACTIVATE"] == [False]
    doc.lock_server_to_respond_y = False
    assert merge_baah_config(raw, doc)["RESPOND_Y"] == 33


@pytest.mark.parametrize("side", ["LEFT", "MIDDLE", "RIGHT"])
def test_grand_assault_stops_at_seven(side):
    key = f"AUTO_GRAND_ASSAULT_{side}_LEVEL"
    doc = normalize_baah_config({"AUTO_ASSAULT_LEVEL": 8, key: 7})
    assert doc.assault_level == 8
    assert getattr(doc, f"grand_assault_{side.lower()}_level") == 7
    with pytest.raises(ValueError):
        normalize_baah_config({key: 8})


@pytest.mark.parametrize(
    "raw",
    [
        {"TIMETABLE_TASK": [[10]]},
        {"SHOP_NORMAL_REFRESH_TIME": 4},
        {"AUTO_ASSAULT_LEVEL": 9},
        {"NORMAL": [[[1, 2]]]},
        {"NORMAL": [[[1, 0, 1]]]},
        {"EVENT_QUEST_LEVEL": [[[0, 2]]]},
        {"ONE_CLICK_RAID": [[[-1, 1]]]},
        {"ONE_CLICK_RAID": [[[0, 1]]]},
        {"ONE_CLICK_RAID": [[[8, 1]]]},
    ],
)
def test_invalid_data(raw):
    with pytest.raises(ValueError):
        normalize_baah_config(raw)


@pytest_asyncio.fixture
async def installation(tmp_path):
    exe = tmp_path / "BAAH.exe"
    exe.touch()
    scripts = ConfigCollection.build([BAAHConfig])
    await scripts.activate()
    uid = scripts.add(BAAHConfig, payload={"script": {"baah_path": str(exe)}})
    await scripts.commit()
    script = scripts[uid]
    for name in ("A", "B"):
        script.users.add(
            BAAHUserConfig, payload={"info": {"name": name, "config_name": "共享.json"}}
        )
    await script.users.commit()
    service = BAAHConfigService(
        get_script=scripts.__getitem__,
        list_scripts=scripts.values,
        template_path=Path(baah_adapter.__file__).parent / "resources/recommended.json",
    )
    return service, script, str(uid)


async def _add_script(scripts, name, exe, bindings):
    uid = scripts.add(
        BAAHConfig, payload={"info": {"name": name}, "script": {"baah_path": exe}}
    )
    await scripts.commit()
    other = scripts[uid]
    for account, binding in bindings.items():
        other.users.add(
            BAAHUserConfig, payload={"info": {"name": account, "config_name": binding}}
        )
    await other.users.commit()
    return other


@pytest_asyncio.fixture
async def shared_script(installation):
    _, script, _ = installation
    return await _add_script(
        script.parent,
        "副托管",
        script.script.baah_path,
        {"C": " 共享 .JSON ", "D": "remote.JSON", "E": "共享.json.json", "F": ""},
    )


@pytest.mark.asyncio
async def test_shared_directory_references_and_rename(installation, shared_script):
    service, script, uid = installation
    await service.create_config(uid, "blank", "共享")
    expected = ["A", "B", "副托管 / C"]
    assert service.list_configs(uid)["configs"][0]["referencedAccounts"] == expected
    assert service.get_config(uid, "共享")["referencedAccounts"] == expected
    assert service.get_config(str(shared_script.uid), "共享")["referencedAccounts"] == [
        "C",
        f"{script.info.name} / A",
        f"{script.info.name} / B",
    ]
    await service.rename_config(uid, "共享", "新文件")
    assert [u.info.config_name for u in script.users.values()] == ["新文件"] * 2
    assert [u.info.config_name for u in shared_script.users.values()] == [
        "新文件",
        "remote.JSON",
        "共享.json.json",
        "",
    ]


@pytest.mark.asyncio
async def test_other_script_alone_blocks_delete(installation, shared_script):
    service, _, uid = installation
    await service.create_config(uid, "blank", "Remote")
    result = await delete_config(scriptId=uid, configName="Remote", service=service)
    assert result["code"] == 409
    assert result["referencedAccounts"] == ["副托管 / D"]
    assert service.get_config_names(uid) == ["Remote"]


@pytest.mark.asyncio
async def test_shared_directory_lock(installation, shared_script):
    service, _, uid = installation
    name = await service.create_config(uid, "blank")
    doc = service.get_config(uid, name)["config"]
    ticket = await shared_script.lock_x()
    try:
        with pytest.raises(RuntimeError, match="托管正在运行"):
            await service.save_config(uid, name, doc, base_config=doc)
        with pytest.raises(RuntimeError, match="托管正在运行"):
            await service.rename_config(uid, name, "新文件")
        with pytest.raises(RuntimeError, match="托管正在运行"):
            await service.delete_config(uid, name)
        with pytest.raises(RuntimeError, match="托管正在运行"):
            await service.create_config(uid, "blank")
    finally:
        await shared_script.unlock(ticket)


@pytest.mark.asyncio
@pytest.mark.parametrize("configured", [True, False])
async def test_unrelated_script_does_not_affect_edits(
    installation, tmp_path, configured
):
    service, script, uid = installation
    exe = tmp_path / "other" / "BAAH.exe"
    exe.parent.mkdir()
    exe.touch()
    other = await _add_script(
        script.parent, "其他托管", exe if configured else None, {"C": "共享"}
    )
    ticket = await other.lock_x()
    try:
        await service.create_config(uid, "blank", "共享")
        assert service.get_config(uid, "共享")["referencedAccounts"] == ["A", "B"]
        await service.rename_config(uid, "共享", "新文件")
        assert next(other.users.values()).info.config_name == "共享"
    finally:
        await other.unlock(ticket)


@pytest.mark.asyncio
async def test_editor_api(installation, tmp_path):
    service, script, uid = installation
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_baah_config_service] = lambda: service
    params = {"scriptId": uid}
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:

        async def create(**kw):
            return (await client.post("/configs", json={**params, **kw})).json()

        assert (await create(mode="blank", name="共享"))["configName"] == "共享"
        assert (await create(mode="recommended", name="共享"))["code"] == 400
        assert (await create(mode="duplicate"))["code"] == 400
        assert (await create(mode="blank", name="../escape"))["code"] == 400
        folder = tmp_path / "BAAH_CONFIGS"
        bad = folder / "bad.json"
        bad.write_bytes(b"{")
        catalog = (await client.get("/configs", params=params)).json()
        assert catalog["baahConfigured"] and catalog["ifManageConfig"]
        broken, good = catalog["configs"]
        assert broken["parseError"] and not good["parseError"]
        assert good["referencedAccounts"] == ["A", "B"]
        assert (await client.get("/configs/bad", params=params)).json()["code"] == 400
        detail = (await client.get("/configs/共享", params=params)).json()
        assert set(detail["managedKeys"]) == {
            *MANAGED_USER_VALUES,
            "TARGET_PORT",
            "TARGET_IP_PATH",
        }
        base = detail["config"]
        config = {**base, "server_type": "PC_EXE_JP"}
        file = folder / "共享.json"
        unknown = {
            "TARGET_PORT": 123,
            "OBJ_NEW": {"nested": [False, None, "x"]},
            "MAIL_PASS": "hidden",
            "EXAM_LEVEL": 2,
        }
        file.write_text(json.dumps({**read_json(file), **unknown}), encoding="utf8")
        save = {**params, "config": config, "baseConfig": base}
        assert (await client.put("/configs/共享", json=save)).json()["code"] == 200
        assert (await client.put("/configs/bad", json=save)).json()["code"] == 400
        assert bad.read_bytes() == b"{"
        raw = read_json(file)
        assert raw["RESPOND_Y"] == 10
        assert all(raw[k] == v for k, v in unknown.items())
        assert (await create(mode="duplicate", sourceName="共享", name="副本"))[
            "code"
        ] == 200
        assert read_json(folder / "副本.json") == raw
        conflict = (await client.delete("/configs/共享", params=params)).json()
        assert conflict["code"] == 409 and conflict["referencedAccounts"] == ["A", "B"]
        rename = await client.post(
            "/configs/共享/rename", json={**params, "newName": "新"}
        )
        assert rename.json()["code"] == 200
        assert [u.info.config_name for u in script.users.values()] == ["新", "新"]
        assert not file.exists() and read_json(folder / "新.json") == raw
        assert (await client.delete("/configs/副本", params=params)).json()[
            "code"
        ] == 200
        assert not (folder / "副本.json").exists()


@pytest.mark.asyncio
async def test_stale_editor_save_preserves_external_changes(installation, tmp_path):
    service, _, uid = installation
    await service.create_config(uid, "blank", "共享")
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_baah_config_service] = lambda: service
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        path = "/configs/共享"
        base = (await client.get(path, params={"scriptId": uid})).json()["config"]
        assert base["buy_ap_add_times"] == 1
        draft = {**base, "cafe_collect": False}
        save = {"scriptId": uid, "config": draft}
        assert (await client.put(path, json=save)).status_code == 422
        file = tmp_path / "BAAH_CONFIGS" / "共享.json"
        write_json(file, {**read_json(file), "BUY_AP_ADD_TIMES": 0})
        external = file.read_bytes()
        result = (await client.put(path, json={**save, "baseConfig": base})).json()
        assert result["code"] == 409 and result["status"] == "error"
        assert "已被外部修改" in result["message"]
        assert file.read_bytes() == external


@pytest.mark.asyncio
async def test_edit_locks(installation, tmp_path):
    service, script, uid = installation
    name = await service.create_config(uid, "blank")
    doc = service.get_config(uid, name)["config"]
    async with update_files.directory_lock(tmp_path.resolve()):
        with pytest.raises(RuntimeError):
            await service.save_config(uid, name, doc, base_config=doc)
        with pytest.raises(RuntimeError):
            await service.rename_config(uid, name, "new")
    ticket = await script.lock_x()
    try:
        with pytest.raises(RuntimeError):
            await service.delete_config(uid, name)
    finally:
        await script.unlock(ticket)


@pytest.mark.asyncio
async def test_rename_collision(installation):
    service, script, uid = installation
    await service.create_config(uid, "blank", "共享")
    await service.create_config(uid, "recommended", "占用")
    with pytest.raises(ValueError):
        await service.rename_config(uid, "共享", "占用")
    assert [u.info.config_name for u in script.users.values()] == [
        "共享.json",
        "共享.json",
    ]
    assert set(service.get_config_names(uid)) == {"共享", "占用"}


@pytest.mark.asyncio
async def test_rename_failure_does_not_touch_users(installation, monkeypatch):
    service, script, uid = installation
    await service.create_config(uid, "blank", "共享")

    def fail_rename(source, target):
        raise PermissionError("文件被占用")

    monkeypatch.setattr(Path, "rename", fail_rename)
    with pytest.raises(PermissionError, match="文件被占用"):
        await service.rename_config(uid, "共享", "新文件")
    assert service.get_config_names(uid) == ["共享"]
    assert [u.info.config_name for u in script.users.values()] == ["共享.json"] * 2


@pytest.mark.asyncio
async def test_rename_rolls_back_on_account_commit_failure(
    installation, shared_script, monkeypatch
):
    service, script, uid = installation
    await service.create_config(uid, "blank", "共享")
    commit = BAAHUserConfig.commit

    async def fail_other_script_commit(user):
        await commit(user)
        if user.info.name == "C":
            assert service.get_config_names(uid) == ["新文件"]
            raise RuntimeError("账号提交失败")

    monkeypatch.setattr(BAAHUserConfig, "commit", fail_other_script_commit)
    with pytest.raises(RuntimeError, match="账号提交失败"):
        await service.rename_config(uid, "共享", "新文件")
    assert service.get_config_names(uid) == ["共享"]
    assert [u.info.config_name for u in script.users.values()] == ["共享.json"] * 2
    assert next(shared_script.users.values()).info.config_name == " 共享 .JSON "


@pytest.mark.asyncio
async def test_noncanonical_file_cannot_alias_another(installation, tmp_path):
    service, _, uid = installation
    await service.create_config(uid, "blank", "demo")
    directory = tmp_path / "BAAH_CONFIGS"
    (directory / "demo.json.json").write_text("{}")
    with pytest.raises(ValueError):
        await service.delete_config(uid, "demo.json")
    assert (directory / "demo.json").is_file()
