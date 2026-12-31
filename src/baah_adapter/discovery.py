# Copyright © 2025-2026 AUTO-MAS Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Find BAAH portable installations from running programs and known shortcuts."""

import os
import sys
from collections.abc import Iterable
from pathlib import Path

import psutil
from auto_mas_core.host.services import script_install

_SHORTCUT_NAMES = (
    "BAAH.lnk",
    "BAAH.exe.lnk",
    "BAAH - Shortcut.lnk",
    "BAAH - 快捷方式.lnk",
)


def _local_executable(value: str) -> Path | None:
    path = Path(value.strip().strip('"'))
    if not path.is_absolute() or path.drive.startswith("\\\\"):
        return None
    if path.name.casefold() != "baah.exe":
        return None
    return path


def _running_targets() -> list[str]:
    targets = []
    for process in psutil.process_iter(["name"], ad_value=None):
        if (process.info["name"] or "").casefold() != "baah.exe":
            continue
        try:
            targets.append(process.exe())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return targets


def _shortcut_targets_in(shell, directories: Iterable[Path]) -> list[str]:
    from pywintypes import com_error

    targets = []
    for directory in directories:
        for name in _SHORTCUT_NAMES:
            shortcut = directory / name
            try:
                if shortcut.is_file():
                    targets.append(str(shell.CreateShortcut(str(shortcut)).TargetPath))
            except (OSError, com_error):
                continue
    return targets


def _shortcut_targets() -> list[str]:
    import pythoncom
    import win32com.client
    from pywintypes import com_error

    pythoncom.CoInitialize()
    try:
        try:
            shell = win32com.client.Dispatch("WScript.Shell")
        except com_error:
            return []
        try:
            directories = []
            for name in ("Desktop", "AllUsersDesktop", "Programs", "AllUsersPrograms"):
                try:
                    folder = Path(str(shell.SpecialFolders(name)))
                except com_error:
                    continue
                if folder.is_absolute() and not folder.drive.startswith("\\\\"):
                    directories.append(folder)
                    if name.endswith("Programs"):
                        directories.append(folder / "BAAH")
            return _shortcut_targets_in(shell, directories)
        finally:
            del shell
    finally:
        pythoncom.CoUninitialize()


def collect_installations(targets: Iterable[str]) -> tuple[Path, ...]:
    """Accept only an executable with the packaged BAAH resource layout."""
    found: dict[str, Path] = {}
    for value in targets:
        target = _local_executable(value)
        if target is None:
            continue
        try:
            path = target.resolve(strict=True)
            if _local_executable(str(path)) is None or not path.is_file():
                continue
            # Official BAAH package.py ships the resource directories below
            # even before its first launch. No account/config files are read.
            root = path.parent
            if not (root / "DATA" / "assets" / "BUTTON").is_dir():
                continue
            if not (root / "DATA" / "CONFIGS" / "LICENSE").is_file():
                continue
            if script_install.read_pe_architecture(path) != "x86_64":
                continue
        except (OSError, ValueError):
            continue
        found.setdefault(os.path.normcase(str(path)), path)
    return tuple(found.values())


def discover_installations() -> tuple[Path, ...]:
    if sys.platform != "win32":
        return ()
    return collect_installations([*_running_targets(), *_shortcut_targets()])
