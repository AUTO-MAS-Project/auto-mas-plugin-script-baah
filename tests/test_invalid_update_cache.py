from __future__ import annotations

import asyncio
import hashlib
import io
import threading
import zipfile
from types import SimpleNamespace
from uuid import uuid4

import pytest
from auto_mas_core.host.models_task import TaskItem, TaskScriptItem
from auto_mas_core.host.services import script_install
from auto_mas_core.host.services_common_update_fluxdown import FluxdownResumableError
from auto_mas_core.host.services_script_install_backup import ManagedInstallBackup
from auto_mas_core.host.utils_common_fluxdown_cli import FluxdownCancelUnconfirmed

from baah_adapter.config import BAAHConfig
from baah_adapter.expander import BAAHExpander
from baah_adapter.tools import managed_recovery, program_update


def _package(*, protected=False):
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("BAAH.exe", b"synthetic executable payload")
        if protected:
            archive.writestr("baah_configs/account.json", b'{"fixture": true}')
    return content.getvalue()


@pytest.fixture
def update(tmp_path, monkeypatch):
    root = tmp_path / "install"
    (root / "DATA" / "CONFIGS").mkdir(parents=True)
    (root / "BAAH.exe").write_bytes(b"old fixture program")
    (root / "DATA" / "CONFIGS" / "software_config.json").write_text(
        '{"NOWVERSION": "BAAH2.5.20"}', encoding="utf-8"
    )
    data_path = tmp_path / "cache"
    cache = data_path / "baah_update"
    old = cache / "download-old"
    old.mkdir(parents=True)
    (old / "previous.zip").write_bytes(b"unrelated earlier download")
    config = SimpleNamespace(
        updates=SimpleNamespace(channel="stable", mirror_chyan_cdk="")
    )
    monkeypatch.setattr(
        program_update,
        "Config",
        SimpleNamespace(
            setting=SimpleNamespace(updates=SimpleNamespace(mirror_chyan_cdk="")),
            proxy=None,
            data_path=data_path,
        ),
    )

    def configure(payload, *, digest=None, size=None, failure=None):
        async def release(_channel):
            return {
                "tag_name": "BAAH2.5.21",
                "assets": [
                    {
                        "name": "BAAH2.5.21_update.zip",
                        "size": len(payload) if size is None else size,
                        "digest": f"sha256:{digest or hashlib.sha256(payload).hexdigest()}",
                    }
                ],
            }

        async def download(_url, destination, **_kwargs):
            destination.write_bytes(payload)
            if failure is not None:
                raise failure
            return len(payload)

        monkeypatch.setattr(program_update, "request_release", release)
        monkeypatch.setattr(program_update, "download_script_package", download)

    return SimpleNamespace(
        root=root, config=config, cache=cache, old=old, configure=configure
    )


def _downloads(update):
    assert (update.old / "previous.zip").read_bytes() == b"unrelated earlier download"
    return [path for path in update.cache.iterdir() if path != update.old]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["bad_digest", "wrong_size", "bad_zip", "protected"])
async def test_integrity_rejected_complete_download_is_removed(update, kind):
    if kind == "bad_digest":
        update.configure(_package(), digest="0" * 64)
    elif kind == "wrong_size":
        payload = _package()
        update.configure(payload, size=len(payload) + 1)
    elif kind == "bad_zip":
        update.configure(b"not a ZIP")
    else:
        update.configure(_package(protected=True))

    for _ in range(2):
        with pytest.raises((ValueError, zipfile.BadZipFile)):
            await program_update.prepare_update(update.root, update.config)
    assert _downloads(update) == []
    assert (update.root / "BAAH.exe").read_bytes() == b"old fixture program"


@pytest.mark.asyncio
async def test_successful_download_remains_owned_by_prepared_update(update):
    payload = _package()
    update.configure(payload)
    result = await program_update.prepare_update(update.root, update.config)
    assert result is not None
    assert result.archive.read_bytes() == payload
    assert _downloads(update) == [result.archive.parent]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        FluxdownCancelUnconfirmed("fixture"),
        FluxdownResumableError("fixture"),
        asyncio.CancelledError(),
    ],
)
async def test_partial_or_unconfirmed_transfer_is_not_removed(update, failure):
    payload = b"incomplete or daemon-owned bytes"
    update.configure(payload, failure=failure)
    with pytest.raises(type(failure)):
        await program_update.prepare_update(update.root, update.config)
    [owned] = _downloads(update)
    assert (owned / "BAAH2.5.21_update.zip").read_bytes() == payload


@pytest.mark.asyncio
async def test_transient_verifier_io_failure_does_not_discard_archive(
    update, monkeypatch
):
    payload = _package()
    update.configure(payload)

    def held_file(*_args):
        raise PermissionError("fixture transient read error")

    monkeypatch.setattr(program_update, "verify_package", held_file)
    with pytest.raises(PermissionError, match="fixture transient read error"):
        await program_update.prepare_update(update.root, update.config)
    [owned] = _downloads(update)
    assert (owned / "BAAH2.5.21_update.zip").read_bytes() == payload


@pytest.mark.asyncio
async def test_cancel_during_actual_host_verifier_worker_preserves_archive(
    update, monkeypatch
):
    payload = _package()
    update.configure(payload)
    started = threading.Event()

    def verify(_path, _size, _digest, cancelled):
        started.set()
        assert cancelled.wait(10), "test verifier timed out"
        raise InterruptedError("fixture verifier cancelled")

    monkeypatch.setattr(program_update, "verify_package", verify)
    task = asyncio.create_task(
        program_update.prepare_update(update.root, update.config)
    )
    assert await asyncio.to_thread(started.wait, 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    [owned] = _downloads(update)
    assert (owned / "BAAH2.5.21_update.zip").read_bytes() == payload


@pytest.mark.asyncio
async def test_rejected_download_does_not_affect_next_valid_update(update):
    update.configure(_package(), digest="0" * 64)
    with pytest.raises(ValueError):
        await program_update.prepare_update(update.root, update.config)
    payload = _package()
    update.configure(payload)
    result = await program_update.prepare_update(update.root, update.config)
    assert result.archive.read_bytes() == payload
    assert _downloads(update) == [result.archive.parent]


@pytest.mark.asyncio
async def test_cleanup_failure_preserves_original_integrity_error(update, monkeypatch):
    update.configure(_package(), digest="0" * 64)

    def cannot_remove(_path):
        raise PermissionError("fixture cleanup denied")

    monkeypatch.setattr(program_update.shutil, "rmtree", cannot_remove)
    with pytest.raises(ValueError) as raised:
        await program_update.prepare_update(update.root, update.config)
    assert "fixture cleanup denied" in raised.value.__notes__[0]
    # Rejected bytes are retained only when filesystem cleanup fails.
    [owned] = _downloads(update)
    assert (owned / "BAAH2.5.21_update.zip").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("install_started", [False, True])
async def test_blocked_managed_update_removes_only_unused_archive(
    update, monkeypatch, install_started
):
    payload = _package()
    update.configure(payload)
    script_id = str(uuid4())
    task = TaskItem()
    await task.activate()
    sid = task.scripts.add(
        TaskScriptItem,
        payload={"info": {"script_id": script_id, "name": "BAAH"}},
    )
    await task.scripts.commit()
    config = BAAHConfig(
        script={"baah_path": update.root / "BAAH.exe"},
        updates={"takeover_enabled": True},
    )
    await config.activate()
    monkeypatch.setattr(script_install, "read_pe_architecture", lambda _: "x86_64")
    # BAAH allows its own background ADB when inspecting a pre-existing install,
    # but not while replacing files. Simulate this exact process identity.
    busy = not install_started
    adb = update.root / "tools" / "adb" / "adb.exe"
    calls = []

    def processes(_fields):
        return [(None, {"exe": str(adb), "name": "adb.exe"})] if busy else []

    async def start_install(adapter):
        nonlocal busy
        calls.append(adapter.prepared.archive)
        busy = True
        # The host cannot confirm the installer has stopped.
        raise TimeoutError("fixture installation timed out")

    monkeypatch.setattr(program_update, "iter_process_info", processes)
    monkeypatch.setattr(managed_recovery.BAAHInstallAdapter, "install", start_install)
    backup = ManagedInstallBackup(update.root, script_id=script_id, script_type="BAAH")

    for _ in range(1 if install_started else 2):
        expander = BAAHExpander(task.scripts[sid], config)
        try:
            with pytest.raises(script_install.InstallUnsafeError):
                await expander._prepare_script_update()
        finally:
            await expander.finish()
        assert expander._directory_lock is None
        assert (update.root / "BAAH.exe").read_bytes() == b"old fixture program"
        observed = _downloads(update)
        if install_started:
            assert len(calls) == 1 and observed == [calls[0].parent]
            assert calls[0].read_bytes() == payload
            assert backup.read()["phase"] == "timed_out"
        else:
            assert calls == [] and observed == []
            assert backup.read() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_after_receipt", [False, True])
async def test_user_stop_during_receipt_snapshot_releases_complete_zip(
    update, monkeypatch, cancel_after_receipt
):
    import baah_adapter.expander as mod

    payload = _package()
    update.configure(payload)
    script_id = str(uuid4())
    task = TaskItem()
    await task.activate()
    sid = task.scripts.add(
        TaskScriptItem, payload={"info": {"script_id": script_id, "name": "BAAH"}}
    )
    await task.scripts.commit()
    config = BAAHConfig(
        script={"baah_path": update.root / "BAAH.exe"},
        updates={"takeover_enabled": True},
    )
    await config.activate()
    monkeypatch.setattr(script_install, "read_pe_architecture", lambda _: "x86_64")
    monkeypatch.setattr(program_update, "iter_process_info", lambda _: [])
    account = update.root / "baah_configs" / "fixture.json"
    account.parent.mkdir()
    account.write_bytes(b'{"keep":"account"}')
    original_files = {
        p: p.read_bytes()
        for p in (
            update.root / "BAAH.exe",
            update.root / "DATA/CONFIGS/software_config.json",
            account,
        )
    }
    original = mod.snapshot_original_receipts
    started = threading.Event()
    completed = threading.Event()
    state = []

    def pause_at_snapshot(root, cancelled):
        # Timing only: slow filesystem before/after real snapshot. Real run_worker owns cancellation.
        if cancel_after_receipt:
            original(root, cancelled)
        started.set()
        assert cancelled.wait(8)
        try:
            if not cancel_after_receipt:
                original(root, cancelled)
        finally:
            state.append(cancelled.is_set())
            completed.set()

    monkeypatch.setattr(mod, "snapshot_original_receipts", pause_at_snapshot)
    installs = []
    real_install = managed_recovery.BAAHInstallAdapter.install

    async def observe_install(adapter):
        installs.append(adapter.prepared.archive)
        return await real_install(adapter)

    monkeypatch.setattr(managed_recovery.BAAHInstallAdapter, "install", observe_install)
    expander = BAAHExpander(task.scripts[sid], config)

    async def attempt():
        try:
            await expander._prepare_script_update()
        finally:
            await expander.finish()

    running = asyncio.create_task(attempt())
    try:
        assert await asyncio.to_thread(started.wait, 8)
        paths = _downloads(update)
        assert (
            len(paths) == 1
            and (paths[0] / "BAAH2.5.21_update.zip").read_bytes() == payload
        )
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
    finally:
        if not running.done():
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)
    assert completed.is_set() and state == [True]
    assert not installs
    assert expander._directory_lock is None
    assert all(p.read_bytes() == b for p, b in original_files.items())
    assert not ManagedInstallBackup(
        update.root, script_id=script_id, script_type="BAAH"
    ).read()
    # Existing snapshot marker, if written, is still needed for next normal startup to settle.
    assert (
        managed_recovery.receipt_backup_path(update.root).exists()
        is cancel_after_receipt
    )
    print(
        "CANCEL",
        cancel_after_receipt,
        "zip_directories",
        len(_downloads(update)),
        "receipt",
        managed_recovery.receipt_backup_path(update.root).exists(),
        flush=True,
    )
    assert _downloads(update) == []
    # A normal retry must settle the receipt and install the already-verified new package.
    monkeypatch.setattr(mod, "snapshot_original_receipts", original)
    expander = BAAHExpander(task.scripts[sid], config)
    await attempt()
    assert len(installs) == 1
    assert expander._directory_lock is None
    assert (update.root / "BAAH.exe").read_bytes() == b"synthetic executable payload"
    assert str(program_update.read_version(update.root)) == "2.5.21"
    assert account.read_bytes() == original_files[account]
    assert not managed_recovery.receipt_backup_path(update.root).exists()
    assert _downloads(update) == []
    print(
        "RETRY",
        cancel_after_receipt,
        "new version",
        program_update.read_version(update.root),
        flush=True,
    )
