import asyncio
from unittest.mock import AsyncMock

import pytest
from app.core import Config, Notify, Publisher
from app.core.notify.task_report import PreparedTaskReport
from app.models import config as models
from app.models.notification.channel import DispatchResult
from auto_mas_core.host.models_task import TaskItem, TaskScriptItem, TaskUserItem

from baah_adapter import auto_proxy
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander

CANCELLED = "\u5df2\u53d6\u6d88"
WAITING = "\u7b49\u5f85"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("count", "policy", "expected_sent", "done"),
    [
        (1, "\u4efb\u4f55\u65f6\u523b", 1, 0),
        (1, "\u4ec5\u5931\u8d25\u65f6", 1, 0),
        (1, "\u4e0d\u63a8\u9001", 0, 0),
        (3, "\u4efb\u4f55\u65f6\u523b", 1, 0),
        (3, "\u4ec5\u5931\u8d25\u65f6", 1, 1),
        (3, "\u4ec5\u5931\u8d25\u65f6", 0, 3),
    ],
)
async def test_actual_cancelled_account_report(
    tmp_path, monkeypatch, count, policy, expected_sent, done
):
    setting = models.GlobalConfig.build(
        payload={"Notify": {"SendTaskResultTime": policy, "IfSendStatistic": False}}
    )
    await setting.activate()
    monkeypatch.setattr(Config, "setting", setting)
    monkeypatch.setattr(Publisher, "send", AsyncMock())
    exe = tmp_path / "BAAH.exe"
    exe.touch()
    config = BAAHConfig(script={"baah_path": exe}, run={"run_times_limit": 1})
    await config.activate()
    for i in range(count):
        config.users.add(
            BAAHUserConfig,
            payload={
                "info": {"name": f"fixture{i}", "enabled": True, "remained_day": 5}
            },
        )
    await config.users.commit()
    root = TaskItem.build()
    await root.activate()
    sid = root.scripts.add(
        TaskScriptItem,
        payload={"info": {"script_id": str(config.uid), "name": "BAAH synthetic"}},
    )
    await root.scripts.commit()
    script = root.scripts[sid]
    await script.set_users(
        [
            TaskUserItem(user_id=str(uid), name=f"fixture{i}")
            for i, uid in enumerate(config.users.keys())
        ]
    )
    await root.set_current_index(0)
    run = BAAHExpander(script, config)
    run._prepare_script_update = AsyncMock()
    entered = asyncio.Event()
    reports, sent, history, workers = [], [], [], []
    cancelled = done < count
    expected_history = ["success"] * done + (["cancelled"] if cancelled else [])
    original = Notify.push_proxy_result

    async def spy(**kwargs):
        assert history == expected_history
        assert workers and all(worker.accomplish.is_set() for worker in workers)
        reports.append(kwargs["report"])
        return await original(**kwargs)

    async def sink(self, payload, *_args, **_kwargs):
        sent.append(payload.text)
        return DispatchResult(queued=True)

    async def save(records):
        history.extend(str(record.status) for record in records)

    monkeypatch.setattr(Notify, "push_proxy_result", spy)
    monkeypatch.setattr(PreparedTaskReport, "dispatch", sink)
    monkeypatch.setattr(auto_proxy, "save_history", save)
    build = run.build_worker

    def wrapped(user, config, *, device=None):
        worker = build(user, config, device=device)
        workers.append(worker)
        worker._check_installation = AsyncMock(return_value="Pass")
        worker._prepare_run = AsyncMock()
        worker.kill_managed_process = AsyncMock()
        worker._restore_managed_config = AsyncMock()
        worker._push_statistic = AsyncMock()
        worker.wait_event = asyncio.Event()

        async def native():
            if user.name in {f"fixture{i}" for i in range(done)}:
                await worker.cur_user_log.set_state(
                    status="Success!", content=["fixture success"]
                )
                return
            entered.set()
            await asyncio.Future()

        worker.run_once = native
        return worker

    run.build_worker = wrapped
    if cancelled:
        run.start()
        try:
            await asyncio.wait_for(entered.wait(), 5)
        finally:
            if run.running:
                await asyncio.wait_for(run.stop(), 5)
    else:
        await asyncio.wait_for(run.run(), 5)
    assert history == expected_history
    expected_statuses = ["\u5b8c\u6210"] * done
    if cancelled:
        expected_statuses += ["\u8fd0\u884c"] + [WAITING] * (count - done - 1)
    assert [user.status for user in script.user_list] == expected_statuses
    assert script.status == (CANCELLED if cancelled else "\u5b8c\u6210")
    assert run.cancelled == cancelled
    assert len(reports) == 1
    print(
        "REPORT",
        reports[0].completed_count,
        reports[0].uncompleted_count,
        "sent",
        len(sent),
        "result",
        ascii(reports[0].result),
        "cancelled",
        run.cancelled,
    )
    assert (reports[0].completed_count, reports[0].uncompleted_count) == (
        done,
        count - done,
    )
    assert all(f"fixture{i}:" in reports[0].result for i in range(count))
    assert len(sent) == expected_sent
