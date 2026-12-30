"""Successful account accounting remains atomic when the parent receipt is lost."""

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from app.execution_session.errors import SessionUnavailable
from app.execution_session.remote_runner import RemoteL3Runner
from app.utils import io as config_io
from auto_mas_core import ConfigCollection, History
from auto_mas_core.host.config import config_manager
from auto_mas_core.host.core import Notify, Publisher
from auto_mas_core.host.utils import UTC4
from remote_account_support import remote_account
from test_daily_rollover_atomic import success, task_worker

from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    [
        "lost_after_parent_commit",
        "lost_before_parent_commit",
        "normal",
        "already_done",
        "unlimited",
        "preflight_failure",
        "native_failure",
        "manual_stop",
    ],
)
async def test_finish_accounting_atomic_remote_parent(tmp_path, monkeypatch, scenario):
    """Real host writeback + actual SDK worker successes, with inert native log."""
    now = datetime.now(tz=UTC4)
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
    initial_count = 3 if scenario == "already_done" else 0
    initial_days = -1 if scenario == "unlimited" else 7
    uid = script.users.add(
        BAAHUserConfig,
        payload={
            "Info": {
                "Name": "account",
                "ConfigName": "Native",
                "RemainedDay": initial_days,
                "Notes": "account-note",
            },
            "Data": {"LastProxyDate": now.isoformat(), "ProxyTimes": initial_count},
            "Notify": {
                "Enabled": True,
                "IfSendMail": True,
                "ToAddress": "fixture@example.invalid",
            },
        },
    )
    sibling_uid = script.users.add(
        BAAHUserConfig,
        payload={
            "info": {"name": "sibling", "config_name": "Other", "remained_day": 12},
            "data": {
                "last_proxy_date": (now - timedelta(days=2)).isoformat(),
                "proxy_times": 8,
            },
        },
    )
    await script.users.commit()
    await config_manager.flush()

    def saved():
        return config_io.read_dict_file(store)["data"][str(sid)]["users"]["data"]

    before = deepcopy(saved())
    assert before[str(uid)]["data"]["proxy_times"] == initial_count
    assert before[str(uid)]["info"]["remained_day"] == initial_days
    original_date = before[str(uid)]["data"]["last_proxy_date"]
    monkeypatch.setattr(Publisher, "send", AsyncMock())
    pushes = AsyncMock()
    history = AsyncMock()
    monkeypatch.setattr(Notify, "push_statistics_report", pushes)
    monkeypatch.setattr(History, "record", history)

    async def remote_run(fault=None, failure=None):
        parent = script.users[uid]
        host_worker = await task_worker(script, parent)
        runner = RemoteL3Runner(host_worker.script_info, script)
        sent, committed = [], []
        managed_view = hasattr(runner, "config")

        pending = {}

        async def dispatch(method, data):
            if method == "cfg.write":
                from app.execution_session.config_wire import unpack

                group, field = data["field"]
                pending.setdefault(group, {})[field] = unpack(data["value"])
            is_commit = method == "patch_user" or (
                method == "cfg.end" and data["commit"] and bool(pending)
            )
            if is_commit:
                sent.append(
                    deepcopy(data["patch"] if method == "patch_user" else pending)
                )
                pending.clear()
                if fault == "before" and len(sent) == 1:
                    if method == "cfg.end":
                        await runner.dispatch(
                            "cfg.close_owner",
                            {"epoch": data["epoch"], "owner": data["owner"]},
                        )
                    raise SessionUnavailable(
                        "synthetic connection loss before parent commit"
                    )
            response = await runner.dispatch(method, data)
            if is_commit:
                committed.append((parent.data.proxy_times, parent.info.remained_day))
                if fault == "after" and len(sent) == 1:
                    raise SessionUnavailable(
                        "synthetic acknowledgement lost after parent commit"
                    )
            return response

        release_error = None
        try:
            async with remote_account(
                runner, BAAHUserConfig, host_worker.user_info, dispatch, monkeypatch
            ) as local:
                worker = BAAHExpander(host_worker.script_info, script).build_worker(
                    host_worker.user_info, local
                )
                if failure:
                    worker._check_installation = AsyncMock(
                        return_value="inert preflight failure"
                        if failure == "preflight_failure"
                        else "Pass"
                    )
                    worker._prepare_run = AsyncMock()
                    worker.kill_managed_process = AsyncMock()
                    worker.wait_event = asyncio.Event()
                    if failure == "native_failure":

                        async def failed_native_run():
                            await worker.check_log(
                                [
                                    "2.5.21 - 03:02 - ERROR : Error occurred: New version detected, auto update is not enabled, please update manually\n"
                                ],
                                datetime.now().astimezone(),
                            )

                        worker.run_once = AsyncMock(side_effect=failed_native_run)
                        await worker.run()
                        worker.run_once.assert_awaited_once()
                    elif failure == "manual_stop":
                        entered = asyncio.Event()
                        hold = asyncio.Event()

                        async def paused_native_run():
                            entered.set()
                            await hold.wait()

                        worker.run_once = AsyncMock(side_effect=paused_native_run)
                        worker.start()
                        try:
                            await asyncio.wait_for(entered.wait(), 5)
                            await asyncio.wait_for(worker.stop(), 5)
                            assert worker.cancelled and not worker.running
                        finally:
                            if worker.running:
                                hold.set()
                                await worker.stop()
                        worker.run_once.assert_awaited_once()
                    else:
                        worker.run_once = AsyncMock()
                        await worker.run()
                        worker.run_once.assert_not_awaited()
                    assert not worker.run_complete
                else:
                    await success(
                        worker,
                        expected_error=SessionUnavailable
                        if managed_view and fault
                        else None,
                    )
        except SessionUnavailable as exc:
            release_error = str(exc)
        await config_manager.flush()
        assert (release_error is not None) == (bool(fault) and not managed_view), (
            release_error
        )
        assert not parent.is_locked
        return sent, committed, managed_view

    fault = (
        "after"
        if scenario == "lost_after_parent_commit"
        else "before"
        if scenario == "lost_before_parent_commit"
        else None
    )
    failure = (
        scenario
        if scenario in {"preflight_failure", "native_failure", "manual_stop"}
        else None
    )
    first_sent, first_applied, managed_view = await remote_run(fault, failure=failure)
    after_one = deepcopy(saved()[str(uid)])
    first_pair = (after_one["data"]["proxy_times"], after_one["info"]["remained_day"])
    if failure:
        second_sent, second_applied = [], []
    else:
        # Verify a fresh account lease from persistent parent state, not child's cache.
        second_sent, second_applied, _ = await remote_run()
    after_two = saved()[str(uid)]
    second_pair = (after_two["data"]["proxy_times"], after_two["info"]["remained_day"])
    print(
        "FINISH ACCOUNTING",
        scenario,
        "FIRST",
        first_pair,
        "PATCH",
        first_sent,
        "APPLIED",
        first_applied,
        "SECOND",
        second_pair,
        "PATCH",
        second_sent,
        "APPLIED",
        second_applied,
        "HISTORY",
        [call.args[0].status for call in history.await_args_list],
    )
    history_statuses = [call.args[0].status for call in history.await_args_list]
    if failure:
        assert (
            history_statuses
            == {
                "preflight_failure": [],
                "native_failure": ["error"],
                "manual_stop": ["cancelled"],
            }[failure]
        )
    else:
        # dev2 reports a lost transport acknowledgement at the actual transaction
        # exit, before history submission; legacy snapshot writes report on release.
        expected_records = 1 if managed_view and fault else 2
        assert history_statuses == ["success"] * expected_records
        assert pushes.await_count == expected_records
    assert saved()[str(sibling_uid)] == before[str(sibling_uid)]
    for row in (after_one, after_two):
        assert row["data"]["last_proxy_date"] == original_date
        assert row["info"]["name"] == before[str(uid)]["info"]["name"]
        assert row["info"]["config_name"] == before[str(uid)]["info"]["config_name"]
        assert row["info"]["notes"] == before[str(uid)]["info"]["notes"]
        assert row["notify"] == before[str(uid)]["notify"]

    if scenario == "lost_after_parent_commit":
        assert first_pair == (1, 6), (
            "a committed successful first task charged the day but lost its count"
        )
        assert second_pair == (2, 6), (
            "next successful task must not charge an already-counted day again"
        )
        assert first_applied == [first_pair]
        assert second_applied == [second_pair]
        assert len(first_sent) == 1
        assert first_sent[0] == {
            "info": {"remained_day": 6},
            "data": {"proxy_times": 1},
        }
    elif scenario == "lost_before_parent_commit":
        assert first_pair == (0, 7) and first_applied == []
        assert second_pair == (1, 6)
    elif failure:
        assert first_sent == [] and first_applied == []
        assert first_pair == second_pair == (0, 7)
    elif scenario == "already_done":
        assert first_pair == (4, 7) and second_pair == (5, 7)
    elif scenario == "unlimited":
        assert first_pair == (1, -1) and second_pair == (2, -1)
    else:
        assert first_pair == (1, 6) and second_pair == (2, 6)
        assert first_applied == [first_pair]
        assert second_applied == [second_pair]
        assert len(first_sent) == 1
        assert first_sent[0] == {
            "info": {"remained_day": 6},
            "data": {"proxy_times": 1},
        }
