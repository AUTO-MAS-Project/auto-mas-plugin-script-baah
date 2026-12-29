"""Backup preview must follow the active native BAAH task pipeline."""

import json
from pathlib import Path

import pytest
from test_native_backup_names import _setup

from baah_adapter.tools.backup_archive import native_backup_root


def _pipeline(tasks, flags):
    return {"TASK_PIPELINE": tasks, "TASK_ONOFF": flags}


def _modern(tasks, flags, *, active=0):
    return {
        "TASK_ORDER_GROUP": {
            "ACTIVATE_IND": active,
            "ALL_PIPELINES": [_pipeline(tasks, flags)],
        }
    }


LEGACY = {
    "TASK_ORDER": ["legacy"],
    "TASK_ACTIVATE": [True],
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tasks_config", "expected"),
    [
        (_modern(["login", "daily", "shop"], [True, False, True]), "login、shop"),
        (_modern([], []), "无"),
        (_modern(["login", "daily"], [False, False]), "无"),
        (_modern(["login", "daily", "shop"], [True]), "login"),
        (_modern(["login"], [False, True]), "无"),
        (
            _modern(
                ["false", "zero", "null", "empty", "list", "true"],
                [False, 0, None, "", [], True],
            ),
            "null、empty、list、true",
        ),
        (
            {
                "TASK_ORDER_GROUP": {
                    "ACTIVATE_IND": 1,
                    "ALL_PIPELINES": [
                        _pipeline(["inactive"], [True]),
                        _pipeline(["daily", "daily", "shop"], [True, True, False]),
                    ],
                }
            },
            "daily、daily",
        ),
        (_modern(["last"], [True], active=-1), "last"),
        ({"TASK_ORDER_GROUP": None}, None),
        ({"TASK_ORDER_GROUP": {}}, None),
        (_modern(["daily"], [True], active=1), None),
        (_modern(["daily"], [True], active="0"), None),
        (_modern(["daily"], None), None),
        (_modern(None, [True]), None),
        ({"TASK_ORDER_GROUP": {"ACTIVATE_IND": 0, "ALL_PIPELINES": []}}, None),
        ({}, "legacy"),
        ({"TASK_ORDER": ["one", "two", "three"], "TASK_ACTIVATE": [True, 0]}, "one"),
        ({"TASK_ORDER": ["one"], "TASK_ACTIVATE": [None]}, "无"),
        ({"TASK_ORDER": []}, None),
    ],
    ids=[
        "active",
        "empty",
        "disabled",
        "short-flags",
        "long-flags",
        "native-false-equality",
        "selected-duplicates",
        "native-negative-index",
        "null-group",
        "missing-group-fields",
        "out-of-range",
        "wrong-index-type",
        "missing-flags",
        "missing-tasks",
        "empty-group",
        "legacy-only",
        "legacy-short-flags",
        "legacy-falsey",
        "legacy-empty",
    ],
)
async def test_backup_preview_uses_current_pipeline(
    tmp_path, monkeypatch, tasks_config, expected
):
    svc, _, uid, native_dir, native, software = await _setup(
        tmp_path, monkeypatch, "Daily", True
    )
    data = {
        "TARGET_IP_PATH": "192.0.2.1",
        "TARGET_PORT": 5555,
        "CLOSE_BAAH_FINISH": True,
        **LEGACY,
        **tasks_config,
    }
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    software_bytes = software.read_bytes()
    native.write_bytes(payload)
    snap = await svc.ensure("native")
    ts = snap["time"]
    archive_dir = native_backup_root(native_dir, str(uid)) / ts
    preview = await svc.preview("native", ts)
    sections = {section["name"]: section for section in preview["sections"]}
    rows = {row["key"]: row["value"] for row in sections["baah"]["rows"]}
    # Preview only: the archive, current configuration and other sections stay identical.
    assert native.read_bytes() == (archive_dir / "Daily.json").read_bytes() == payload
    assert (
        software.read_bytes()
        == (archive_dir / "software_config.json").read_bytes()
        == software_bytes
    )
    assert (await svc.preview("native", ts)) == preview
    assert [item["time"] for item in await svc.list("native")] == [ts]
    assert rows["配置文件名"] == "Daily"
    assert rows["目标设备"] == "192.0.2.1:5555"
    assert sections["software"]["rows"] == [{"key": "日志写文件", "value": "开启"}]
    assert sections["details"]["groups"][0]["rows"] == [
        {"key": "运行结束自动关闭 BAAH", "value": "开启"}
    ]
    assert rows.get("已启用任务") == expected


@pytest.mark.asyncio
async def test_recommended_config_preview_matches_active_native_pipeline(
    tmp_path, monkeypatch
):
    svc, _, _, _, native, _ = await _setup(tmp_path, monkeypatch, "Daily", True)
    template = (
        Path(__file__).resolve().parents[1]
        / "src/baah_adapter/resources/recommended.json"
    )
    source = template.read_bytes()
    native.write_bytes(source)
    data = json.loads(source)
    group = data["TASK_ORDER_GROUP"]
    selected = group["ALL_PIPELINES"][group["ACTIVATE_IND"]]
    # BAAH 2.5.21 return_now_activate_pipeline pads absent flags as False;
    # AllTask skips only entries whose flags compare equal to False.
    expected = [
        name
        for name, flag in zip(selected["TASK_PIPELINE"], selected["TASK_ONOFF"])
        if flag not in (False,)
    ]
    snap = await svc.ensure("native")
    preview = await svc.preview("native", snap["time"])
    rows = {row["key"]: row["value"] for row in preview["sections"][0]["rows"]}
    print(
        "RECOMMENDED_ACTIVE_TASKS",
        len(expected),
        "legacy",
        sum(bool(flag) for flag in data["TASK_ACTIVATE"]),
        "preview",
        len(rows["已启用任务"].split("、")),
    )
    assert native.read_bytes() == source
    assert rows["已启用任务"] == ("、".join(expected) or "无")
