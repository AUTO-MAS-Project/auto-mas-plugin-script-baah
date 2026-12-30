"""Exercise both official account transports without replacing the host store."""

import asyncio
from contextlib import asynccontextmanager
from contextvars import copy_context
from functools import partial

from anyio.from_thread import start_blocking_portal
from app.execution_session.rpc_bridge import Accounts


@asynccontextmanager
async def remote_account(runner, account_type, user, dispatch, monkeypatch):
    """Keep the legacy snapshot protocol and mount dev2's real managed view."""
    managed_view = hasattr(runner, "config")
    host_context = copy_context()

    class Loopback:
        statistics = set()
        disconnected = False

        def close_owner(self, epoch, owner):
            # The per-lease host cleanup is exercised by release_user/close below.
            pass

        async def call(self, method, **data):
            if not managed_view:
                return await dispatch(method, data)
            return await asyncio.create_task(
                dispatch(method, data), context=host_context
            )

    bridge = Loopback()
    if not managed_view:
        async with Accounts(bridge, account_type).open(user) as entry:
            yield entry
        return

    from app.config.core.remote import transaction_bridge

    # Same dispatch/portal arrangement used by SDK dev2 tests/core/conftest.py:
    # synchronous child reads/writes must reach the live host service on its loop.
    with start_blocking_portal() as portal:
        host_loop = portal.call(asyncio.get_running_loop)

        def on_host(method):
            async def forwarded(*args):
                if asyncio.get_running_loop() is host_loop:
                    return await method(*args)
                return await asyncio.wrap_future(portal.start_task_soon(method, *args))

            return forwarded

        def call_sync(method, data):
            return portal.call(partial(bridge.call, method, **data))

        bridge.call_sync = call_sync
        with monkeypatch.context() as patch:
            for name in ("dispatch", "detach", "close"):
                patch.setattr(
                    runner.config, name, on_host(getattr(runner.config, name))
                )
            accounts = Accounts(bridge, account_type)
            try:
                async with accounts.open(user) as entry:
                    token = transaction_bridge.set(accounts.config)
                    try:
                        yield entry
                    finally:
                        transaction_bridge.reset(token)
            finally:
                await runner.config.close()
