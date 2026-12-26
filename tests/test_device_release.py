import asyncio
from types import SimpleNamespace

import pytest
from auto_mas_core import UserExpander

import baah_adapter.expander as expander_module
from baah_adapter.expander import BAAHExpander


@pytest.mark.asyncio
@pytest.mark.parametrize("result", [True, False, "cancelled"])
async def test_independent_device_close_precedes_release(monkeypatch, result):
    expander = BAAHExpander.__new__(BAAHExpander)
    device = object()
    expander.device = object()
    expander._user_device = device
    expander._user_game_ticket = object()
    expander._opened_dispatch_worker = None
    first = SimpleNamespace(device=device, if_manage_config=True)
    last = SimpleNamespace(device=device, if_manage_config=True)
    expander.record_opened_device(first)
    expander.record_opened_device(last)

    events = []

    async def close(owner):
        assert owner is last
        assert owner.device is expander._user_device
        assert expander._user_game_ticket is not None
        events.append("close")
        if result == "cancelled":
            raise asyncio.CancelledError
        return result

    async def release(self):
        events.append("release")
        self._user_game_ticket = None
        self._user_device = None

    monkeypatch.setattr(expander_module, "close_emulator", close)
    # Both SDK releases have a real, different resource-return hook.
    hook = (
        "_release_dispatch_device"
        if hasattr(UserExpander, "_release_dispatch_device")
        else "_release_user_resources"
    )
    monkeypatch.setattr(UserExpander, hook, release)

    if result == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            await getattr(expander, hook)()
    else:
        await getattr(expander, hook)()
    assert events == ["close", "release"]
    # A repeated resource-finalizer call in dev6 must not close again.
    await getattr(expander, hook)()
    assert events == ["close", "release", "release"]
