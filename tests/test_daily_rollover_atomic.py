"""Daily date and usage counter must persist as one business update."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from app.utils import io as config_io
from auto_mas_core import ConfigCollection, History
from auto_mas_core.host.config import config_manager
from auto_mas_core.host.core import Notify, Publisher
from auto_mas_core.host.models_task import TaskItem, TaskScriptItem, TaskUserItem
from auto_mas_core.host.utils import UTC4

from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander


async def task_worker(script, account):
    item = TaskItem()
    await item.activate()
    tid = item.scripts.add(
        TaskScriptItem,
        payload={"info": {"script_id": str(script.uid), "name": "fixture"}},
    )
    await item.scripts.commit()
    row = item.scripts[tid]
    uid = row.users.add(
        TaskUserItem, payload={"info": {"user_id": str(account.uid), "name": "fixture"}}
    )
    await row.users.commit()
    return BAAHExpander(row, script).build_worker(row.users[uid], account)


async def success(worker, *, expected_error=None):
    worker._check_installation = AsyncMock(return_value="Pass")
    worker._prepare_run = AsyncMock()
    worker.wait_event = asyncio.Event()

    async def run_once():
        await worker.check_log(
            ["2.5.21 - 03:02 - INFO : All tasks are finished\n"],
            datetime.now().astimezone(),
        )

    worker.run_once = AsyncMock(side_effect=run_once)
    worker.kill_managed_process = AsyncMock()
    await worker.run()
    assert worker.run_complete
    if expected_error is None:
        assert worker.error is None
    else:
        assert isinstance(worker.error, expected_error)
    worker.run_once.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario", ["cancel_rollover", "cancel_after_reset", "normal_rollover", "same_day"]
)
async def test_daily_rollover_durable_cancel_and_next_success(
    monkeypatch, tmp_path, scenario
):
    today = datetime.now(tz=UTC4)
    date = today if scenario == "same_day" else today - timedelta(days=1)
    exe = tmp_path / "BAAH.exe"
    exe.touch()
    store = tmp_path / "scripts.yaml"
    scripts = ConfigCollection.build([BAAHConfig], file=store)
    await scripts.activate()
    sid = scripts.add(
        BAAHConfig,
        payload={"script": {"baah_path": str(exe)}, "run": {"run_times_limit": 1}},
    )
    await scripts.commit()
    script = scripts[sid]
    uid = script.users.add(
        BAAHUserConfig,
        payload={
            "Info": {
                "Name": "keep",
                "ConfigName": "Native",
                "RemainedDay": 7,
                "Notes": "keep-note",
            },
            "Data": {"LastProxyDate": date.isoformat(), "ProxyTimes": 3},
            "Notify": {
                "Enabled": True,
                "IfSendMail": True,
                "ToAddress": "fixture@example.invalid",
            },
        },
    )
    await script.users.commit()
    account = script.users[uid]
    await config_manager.flush()

    def saved():
        return config_io.read_dict_file(store)["data"][str(sid)]["users"]["data"][
            str(uid)
        ]

    original = saved()
    assert (
        original["data"]["proxy_times"] == 3 and original["info"]["remained_day"] == 7
    )
    pushes = AsyncMock()
    history = AsyncMock()
    monkeypatch.setattr(Publisher, "send", AsyncMock())
    monkeypatch.setattr(Notify, "push_statistics_report", pushes)
    monkeypatch.setattr(History, "record", history)
    if scenario in ("cancel_rollover", "cancel_after_reset"):
        commit_finished = asyncio.Event()
        pause = asyncio.Event()
        original_commit = BAAHUserConfig.commit
        armed = True
        observed = {}

        async def pause_first_completed_commit(self):
            nonlocal armed
            await original_commit(self)
            if self is account and armed:
                armed = False
                # Only flush a completed root commit; don't flush an open transaction.
                # The file is the real host's persistence, not an invented mock store.
                if not config_manager.in_transaction:
                    await config_manager.flush()
                observed.update(saved()["data"])
                commit_finished.set()
                await pause.wait()

        with monkeypatch.context() as patch:
            if scenario == "cancel_rollover":
                patch.setattr(BAAHUserConfig, "commit", pause_first_completed_commit)
            worker = await task_worker(script, account)

            async def pause_after_reset():
                await config_manager.flush()
                observed.update(saved()["data"])
                commit_finished.set()
                await pause.wait()
                return "preflight fixture"

            worker._check_installation = AsyncMock(side_effect=pause_after_reset)
            worker._prepare_run = AsyncMock()
            worker.run_once = AsyncMock()
            worker.kill_managed_process = AsyncMock()
            worker.start()
            try:
                await asyncio.wait_for(commit_finished.wait(), 5)
                await asyncio.wait_for(worker.stop(), 5)  # actual SDK TaskBase.stop()
                assert worker.cancelled and not worker.running
                if scenario == "cancel_rollover":
                    worker._check_installation.assert_not_awaited()
                else:
                    worker._check_installation.assert_awaited_once()
                worker.run_once.assert_not_awaited()
            finally:
                if worker.running:
                    pause.set()
                    await worker.stop()
        await config_manager.flush()
        after = saved()
        print("CANCEL PERSISTED", observed, after["data"])
        old_day = date.date()
        new_day = today.date()
        persisted_day = (
            datetime.fromisoformat(str(after["data"]["last_proxy_date"]))
            .astimezone(UTC4)
            .date()
        )
        coherent = (persisted_day, after["data"]["proxy_times"]) in {
            (old_day, 3),
            (new_day, 0),
        }
        assert after["info"]["remained_day"] == 7
        if scenario == "cancel_after_reset":
            assert (persisted_day, after["data"]["proxy_times"]) == (new_day, 0)
        # The next independent worker rematerializes the actual on-disk document.

        second_store = tmp_path / "reload.yaml"
        second_store.write_bytes(store.read_bytes())
        reloaded = ConfigCollection.build([BAAHConfig], file=second_store)
        await reloaded.activate()
        script = reloaded[sid]
        account = script.users[uid]
        store = second_store
    else:
        coherent = True
    before_success = saved()
    assert before_success["info"]["name"] == original["info"]["name"]
    assert before_success["info"]["notes"] == original["info"]["notes"]
    assert before_success["notify"] == original["notify"]
    await success(await task_worker(script, account))
    await config_manager.flush()
    one = saved()
    expected_count = 4 if scenario == "same_day" else 1
    expected_remained = 7 if scenario == "same_day" else 6
    print("AFTER NEXT SUCCESS", scenario, one["data"], one["info"]["remained_day"])
    await success(await task_worker(script, account))
    await config_manager.flush()
    two = saved()
    print("AFTER SECOND SUCCESS", scenario, two["data"], two["info"]["remained_day"])
    assert history.await_count == 2 and all(
        call.args[0].status == "success" for call in history.await_args_list
    )
    assert pushes.await_count == 2
    assert coherent, (
        "persisted rollover date/count became inconsistent during an actual SDK stop"
    )
    assert (one["data"]["proxy_times"], one["info"]["remained_day"]) == (
        expected_count,
        expected_remained,
    )
    assert (two["data"]["proxy_times"], two["info"]["remained_day"]) == (
        expected_count + 1,
        expected_remained,
    )
    assert (
        two["info"]["name"] == original["info"]["name"]
        and two["info"]["notes"] == original["info"]["notes"]
    )
    assert two["notify"] == original["notify"]


@pytest.mark.asyncio
async def test_remote_worker_sends_one_acknowledged_rollover_patch(
    tmp_path, monkeypatch
):
    """The real worker bridge must not expose a date-only parent write."""
    from app.execution_session.remote_runner import RemoteL3Runner
    from remote_account_support import remote_account

    exe = tmp_path / "BAAH.exe"
    exe.touch()
    store = tmp_path / "remote-parent.yaml"
    scripts = ConfigCollection.build([BAAHConfig], file=store)
    await scripts.activate()
    sid = scripts.add(BAAHConfig, payload={"script": {"baah_path": str(exe)}})
    await scripts.commit()
    script = scripts[sid]
    yesterday = datetime.now(tz=UTC4) - timedelta(days=1)
    uid = script.users.add(
        BAAHUserConfig,
        payload={
            "info": {"remained_day": 7, "config_name": "Native"},
            "data": {"last_proxy_date": yesterday.isoformat(), "proxy_times": 3},
        },
    )
    await script.users.commit()
    parent = script.users[uid]
    await config_manager.flush()
    host_worker = await task_worker(script, parent)
    runner = RemoteL3Runner(host_worker.script_info, script)
    sent = []
    readbacks = []

    pending = {}

    async def dispatch(method, data):
        if method == "cfg.write":
            from app.execution_session.config_wire import unpack

            group, field = data["field"]
            pending.setdefault(group, {})[field] = unpack(data["value"])
        result = await runner.dispatch(method, data)
        if method == "patch_user" or (
            method == "cfg.end" and data["commit"] and pending
        ):
            sent.append(data["patch"] if method == "patch_user" else pending.copy())
            pending.clear()
            readbacks.append(
                (parent.data.last_proxy_date.date(), parent.data.proxy_times)
            )
        return result

    monkeypatch.setattr(Publisher, "send", AsyncMock())
    monkeypatch.setattr(Notify, "push_statistics_report", AsyncMock())
    monkeypatch.setattr(History, "record", AsyncMock())
    async with remote_account(
        runner, BAAHUserConfig, host_worker.user_info, dispatch, monkeypatch
    ) as local:
        worker = BAAHExpander(host_worker.script_info, script).build_worker(
            host_worker.user_info, local
        )
        worker._check_installation = AsyncMock(return_value="inert preflight")
        worker._prepare_run = AsyncMock()
        worker.run_once = AsyncMock()
        await worker.main_logic()
        worker._prepare_run.assert_not_awaited()
        worker.run_once.assert_not_awaited()
        await config_manager.flush()
    await config_manager.flush()
    persisted = config_io.read_dict_file(store)["data"][str(sid)]["users"]["data"][
        str(uid)
    ]
    print("REMOTE PATCHES", sent, "PARENT READBACKS", readbacks)
    assert not parent.is_locked
    assert persisted["data"]["proxy_times"] == 0
    assert persisted["info"]["remained_day"] == 7
    assert len(sent) == 1
    assert set(sent[0]) == {"data"}
    assert set(sent[0]["data"]) == {"last_proxy_date", "proxy_times"}
    assert sent[0]["data"]["proxy_times"] == 0
    assert readbacks == [(datetime.now(tz=UTC4).date(), 0)]
