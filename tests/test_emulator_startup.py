import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from auto_mas_core.host.models_task import TaskItem, TaskScriptItem, TaskUserItem

from baah_adapter.auto_proxy import AutoProxyTask
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("independent", "managed", "open_success", "expected_record"),
    [
        (True, True, True, True),
        (False, True, True, False),
        (True, False, True, False),
        (True, True, False, False),
    ],
)
async def test_start_uses_the_device_passed_to_the_worker(
    tmp_path, monkeypatch, independent, managed, open_success, expected_record
):
    root = TaskItem()
    await root.activate()
    script_id = root.scripts.add(
        TaskScriptItem, payload={"info": {"script_id": str(uuid4())}}
    )
    await root.scripts.commit()
    script = root.scripts[script_id]
    user_id = script.users.add(
        TaskUserItem, payload={"info": {"user_id": str(uuid4()), "name": "test"}}
    )
    await script.users.commit()
    executable = tmp_path / "BAAH.exe"
    executable.touch()
    config = BAAHConfig(script={"baah_path": executable})
    account = BAAHUserConfig()
    await config.activate()
    await account.activate()
    device = SimpleNamespace(device_uid=uuid4())
    expander = BAAHExpander(script, config, device=None if independent else device)
    expander._user_device = device
    if independent:
        expander._user_game_ticket = object()
    worker = expander.build_worker(script.users[user_id], account, device=device)
    worker.if_manage_config = managed
    emulator = SimpleNamespace(
        open=AsyncMock(return_value=SimpleNamespace(adb_address="127.0.0.1:5555"))
    )
    if not open_success:
        emulator.open.side_effect = RuntimeError("fixture open failed")
    monkeypatch.setattr(AutoProxyTask, "emulator", property(lambda _: emulator))
    failure = AsyncMock()
    monkeypatch.setattr(worker, "handle_pre_script_error", failure)

    assert await worker._ensure_emulator_online() is open_success
    emulator.open.assert_awaited_once_with(str(device.device_uid), allow_mod_avd=True)
    if open_success:
        assert worker.emulator_adb_address == "127.0.0.1:5555"
        failure.assert_not_awaited()
    else:
        failure.assert_awaited_once()
    assert (expander._opened_dispatch_worker is worker) is expected_record


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["private", "ordinary", "env_error", "launch_error"])
async def test_baah_launch_forwards_selected_device_process_environment(
    tmp_path, monkeypatch, case
):
    root = TaskItem()
    await root.activate()
    sid = root.scripts.add(
        TaskScriptItem, payload={"info": {"script_id": str(uuid4())}}
    )
    await root.scripts.commit()
    script = root.scripts[sid]
    uid = script.users.add(
        TaskUserItem, payload={"info": {"user_id": str(uuid4()), "name": "test"}}
    )
    await script.users.commit()
    executable = tmp_path / "BAAH.exe"
    executable.touch()
    config = BAAHConfig(script={"baah_path": executable})
    account = BAAHUserConfig()
    await config.activate()
    await account.activate()
    parent = SimpleNamespace(device_uid=uuid4())
    selected = SimpleNamespace(device_uid=uuid4())
    expander = BAAHExpander(script, config, device=parent)
    expander._user_device = selected
    worker = expander.build_worker(script.users[uid], account, device=selected)
    worker.user_config_path = tmp_path / "fixture.json"
    private_env = {
        "ANDROID_ADB_SERVER_PORT": "32222",
        "ADB_LOCAL_TRANSPORT_MAX_PORT": "5554",
        "FIXTURE_KEEP": "preserved",
    }
    expected = None if case == "ordinary" else private_env
    env_error = RuntimeError("environment unavailable")
    launch_error = RuntimeError("process start failed")
    emulator = SimpleNamespace(
        process_env=AsyncMock(
            return_value=expected,
            side_effect=env_error if case == "env_error" else None,
        )
    )
    monkeypatch.setattr(AutoProxyTask, "emulator", property(lambda _: emulator))
    open_process = AsyncMock(
        side_effect=launch_error if case == "launch_error" else None
    )
    worker.process_manager = SimpleNamespace(open_process=open_process)
    failure = AsyncMock()
    monkeypatch.setattr(worker, "handle_pre_script_error", failure)
    # Stop after the real launch call, before the BAAH log-wait loop.
    stop_after_launch = AsyncMock(side_effect=asyncio.CancelledError)
    monkeypatch.setattr(type(worker.script_info), "set_log", stop_after_launch)

    if case in ("env_error", "launch_error"):
        await worker._run_launched()
        failure.assert_awaited_once()
        assert failure.await_args.args[1] is (
            env_error if case == "env_error" else launch_error
        )
        assert not worker._replay.started
    else:
        with pytest.raises(asyncio.CancelledError):
            await worker._run_launched()
        failure.assert_not_awaited()
        assert worker._replay.started

    emulator.process_env.assert_awaited_once_with(str(selected.device_uid))
    if case == "env_error":
        open_process.assert_not_awaited()
    else:
        open_process.assert_awaited_once_with(executable, "fixture.json", env=expected)
