"""Account preflight failures stay visible in the actual task summary."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from auto_mas_core import History
from auto_mas_core.host.core import Notify, Publisher
from auto_mas_core.host.models_task import TaskItem, TaskScriptItem, TaskUserItem

from baah_adapter.auto_proxy import AutoProxyTask
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("bound", "config_name", "expected"),
    [
        (False, "Existing", "未完成模拟器配置"),
        (True, "", "未填写"),
        (True, "MissingFixture", "MissingFixture.json"),
    ],
)
async def test_preflight_failure_reason_reaches_task_report(
    tmp_path, monkeypatch, bound, config_name, expected
):
    root = TaskItem()
    await root.activate()
    sid = root.scripts.add(
        TaskScriptItem,
        payload={"info": {"script_id": str(uuid4()), "name": "BAAH"}},
    )
    await root.scripts.commit()
    script = root.scripts[sid]
    uid = script.users.add(
        TaskUserItem, payload={"info": {"user_id": str(uuid4()), "name": "Fixture"}}
    )
    await script.users.commit()
    user = script.users[uid]

    exe = tmp_path / "BAAH.exe"
    exe.touch()
    native_dir = tmp_path / "BAAH_CONFIGS"
    native_dir.mkdir()
    (native_dir / "Existing.json").write_text("{}", encoding="utf-8")
    config = BAAHConfig(script={"baah_path": exe, "push_log_enabled": False})
    account = BAAHUserConfig(info={"config_name": config_name})
    await config.activate()
    await account.activate()
    expander = BAAHExpander(script, config)
    worker = expander.build_worker(user, account)
    emulator = SimpleNamespace(open=AsyncMock()) if bound else None
    monkeypatch.setattr(AutoProxyTask, "emulator", property(lambda _: emulator))
    publisher, report_sender, statistics_sender, history = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    monkeypatch.setattr(Publisher, "send", publisher)
    monkeypatch.setattr(Notify, "push_proxy_result", report_sender)
    monkeypatch.setattr(Notify, "push_statistics_report", statistics_sender)
    monkeypatch.setattr(History, "record", history)

    await worker.main_task()
    await worker.final_task()
    expander._installation_ready = True
    expander.begin_time = "2026-12-26 16:00:00"
    await expander.finish()

    reason = worker.check_result
    assert expected in reason
    assert user.status == "异常" and worker.process_manager is None
    records = list(user.log_record.values())
    assert len(records) == 1
    assert records[0].status == reason and list(records[0].content) == [reason + "\n"]
    assert reason in user.result
    report_sender.assert_awaited_once()
    report = report_sender.await_args.kwargs["report"]
    assert report.completed_count == 0 and report.uncompleted_count == 1
    assert reason in report.result and "未开始运行" not in report.result
    matches = [
        call.kwargs["data"].message
        for call in publisher.await_args_list
        if reason in getattr(call.kwargs.get("data"), "message", "")
    ]
    assert matches == [f"账号 Fixture 检查未通过: {reason}"]
    if emulator is not None:
        emulator.open.assert_not_awaited()
    history.assert_not_awaited()
    statistics_sender.assert_not_awaited()
