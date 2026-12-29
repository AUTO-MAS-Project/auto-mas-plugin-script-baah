#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   This file is part of AUTO-MAS.
#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.
#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
#   the GNU Affero General Public License for more details.
#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.
#   Contact: DLmaster_361@163.com
"""BAAH 原生配置管理。"""

import json
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from auto_mas_core.host.config import ConfigEntry, config_manager
from auto_mas_core.host.utils import update_files

from .config import BAAHConfig, BAAHUserConfig
from .config_schema import (
    TASK_NAMES,
    BaahEditorConfig,
    merge_baah_config,
    normalize_baah_config,
)
from .tools.config_manager import (
    CONFIG_DIR_NAME,
    MANAGED_USER_VALUES,
    list_config_names,
    read_json,
    resolve_config_name,
    write_json,
)

CreateMode = Literal["recommended", "blank", "duplicate"]


class ConfigConflictError(ValueError):
    """编辑期间磁盘上的受管字段已变化。"""


class ConfigReferencedError(ValueError):
    def __init__(self, accounts: list[str]):
        self.accounts = accounts
        super().__init__("配置仍被账号引用：" + "、".join(accounts))


def _path(directory: Path, name: str) -> Path:
    # 列表返回文件 stem。已有文件名若含额外的 .json 或首尾空格，不能误操作同目录的另一份文件。
    if resolve_config_name(name) != name:
        raise ValueError(f"请在 BAAH 中修正非标准配置名：{name}")
    path = directory / f"{name}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"配置不存在或不是普通文件：{name}")
    return path


def _references(
    scripts: list[BAAHConfig], name: str
) -> Iterator[tuple[str, BAAHUserConfig]]:
    target = name.casefold()
    for script in scripts:
        prefix = "" if script is scripts[0] else f"{script.info.name} / "
        for user in script.users.values():
            try:
                binding = resolve_config_name(user.info.config_name or "")
            except ValueError:
                continue
            if binding.casefold() == target:
                yield prefix + user.info.name, user


class BAAHConfigService:
    def __init__(
        self,
        *,
        get_script: Callable[[uuid.UUID], ConfigEntry],
        template_path: Path,
        list_scripts: Callable[[], Iterable[ConfigEntry]] | None = None,
    ) -> None:
        self._get_script = get_script
        self._list_scripts = list_scripts
        self._template_path = template_path

    def _script(self, script_id: str) -> BAAHConfig:
        script = self._get_script(uuid.UUID(script_id))
        if not isinstance(script, BAAHConfig):
            raise TypeError("托管配置类型错误, 不是 BAAH 类型")
        return script

    @staticmethod
    def _directory(script: BAAHConfig) -> Path:
        exe = script.script.baah_path
        if exe is None or not exe.is_file():
            raise ValueError("请先设置有效的 BAAH 主程序路径")
        return exe.parent / CONFIG_DIR_NAME

    def _same_directory_scripts(
        self, script: BAAHConfig, directory: Path
    ) -> list[BAAHConfig]:
        """当前托管排在首位，其余共用配置目录的托管按宿主顺序排列。"""
        if self._list_scripts is None:
            return [script]
        directory = directory.resolve()
        scripts = {script.uid: script}
        for other in self._list_scripts():
            if not isinstance(other, BAAHConfig) or other.uid in scripts:
                continue
            exe = other.script.baah_path
            if (
                exe is not None
                and (exe.parent / CONFIG_DIR_NAME).resolve() == directory
            ):
                scripts[other.uid] = other
        return list(scripts.values())

    @asynccontextmanager
    async def _editing(self, script_id: str):
        script = self._script(script_id)
        directory = self._directory(script)
        scripts = self._same_directory_scripts(script, directory)
        if any(other.is_locked for other in scripts):
            raise RuntimeError("托管正在运行，请停止后再修改配置")
        lock = update_files.directory_lock(directory.parent.resolve())
        if lock.locked():
            raise RuntimeError("BAAH 目录正在使用，请等待任务结束后重试")
        async with lock:
            yield scripts, directory

    def get_config_names(self, script_id: str) -> list[str]:
        exe = self._script(script_id).script.baah_path
        return list_config_names(exe.parent / CONFIG_DIR_NAME) if exe else []

    def list_configs(self, script_id: str) -> dict:
        script = self._script(script_id)
        exe = script.script.baah_path
        configured = exe is not None and exe.is_file()
        items = []
        if configured:
            directory = self._directory(script)
            scripts = self._same_directory_scripts(script, directory)
            for name in list_config_names(directory):
                item = dict(
                    name=name,
                    referencedAccounts=[
                        label for label, _ in _references(scripts, name)
                    ],
                    parseError=None,
                    serverType=None,
                    pipelineCount=0,
                    activePipelineIndex=0,
                    enabledTaskCount=0,
                )
                try:
                    doc = normalize_baah_config(read_json(_path(directory, name)))
                except (ValueError, OSError) as exc:
                    item["parseError"] = str(exc)
                else:
                    group = doc.task_order_group
                    active = group.pipelines[group.active_index]
                    item.update(
                        serverType=doc.server_type,
                        pipelineCount=len(group.pipelines),
                        activePipelineIndex=group.active_index,
                        enabledTaskCount=sum(t.enabled for t in active.tasks),
                    )
                items.append(item)
        return dict(
            configs=items,
            ifManageConfig=script.script.if_manage_config,
            baahConfigured=configured,
        )

    def get_config(self, script_id: str, name: str) -> dict:
        script = self._script(script_id)
        path = _path(self._directory(script), name)
        scripts = self._same_directory_scripts(script, path.parent)
        return dict(
            config=normalize_baah_config(read_json(path)),
            referencedAccounts=[label for label, _ in _references(scripts, path.stem)],
            ifManageConfig=script.script.if_manage_config,
            managedKeys=[*MANAGED_USER_VALUES, "TARGET_IP_PATH", "TARGET_PORT"],
            taskNames=TASK_NAMES,
        )

    async def save_config(
        self,
        script_id: str,
        name: str,
        config: BaahEditorConfig,
        base_config: BaahEditorConfig,
    ) -> None:
        async with self._editing(script_id) as (_, directory):
            path = _path(directory, name)
            raw = read_json(path)
            if normalize_baah_config(raw) != base_config:
                raise ConfigConflictError("配置文件已被外部修改，请重新打开后再保存")
            write_json(path, merge_baah_config(raw, config))

    async def create_recommended_config(self, script_id: str) -> str:
        return await self.create_config(script_id, "recommended")

    async def create_config(
        self, script_id: str, mode: CreateMode, name: str = "", source_name: str = ""
    ) -> str:
        async with self._editing(script_id) as (_, directory):
            if mode == "recommended":
                base = "推荐配置"
                raw = read_json(self._template_path)
                if not raw:
                    raise RuntimeError("推荐配置模板缺失或为空，请修复 MAS 安装")
            elif mode == "duplicate":
                source = _path(directory, source_name)
                base = source.stem + "_副本"
                raw = read_json(source)
                normalize_baah_config(raw)
            else:
                base = "空白配置"
                raw = merge_baah_config(
                    {}, normalize_baah_config({"SERVER_TYPE": "CN"})
                )
            if name.strip():
                base = resolve_config_name(name)
            payload = json.dumps(raw, ensure_ascii=False, indent=4) + "\n"
            directory.mkdir(exist_ok=True)
            index = 1
            while True:
                candidate = base if index == 1 else f"{base}_{index}"
                path = directory / f"{candidate}.json"
                try:
                    handle = path.open("x", encoding="utf-8", newline="\n")
                except FileExistsError:
                    if name.strip():
                        raise ValueError("同名配置已存在") from None
                    index += 1
                    continue
                try:
                    with handle:
                        handle.write(payload)
                except BaseException:
                    path.unlink(missing_ok=True)
                    raise
                return candidate

    async def rename_config(self, script_id: str, name: str, new_name: str) -> str:
        async with self._editing(script_id) as (scripts, directory):
            source = _path(directory, name)
            target = directory / f"{resolve_config_name(new_name)}.json"
            if target.exists():
                raise ValueError("同名配置已存在")
            source.rename(target)
            try:
                async with config_manager.transaction():
                    for _, user in _references(scripts, source.stem):
                        user.info.config_name = target.stem
                        await user.commit()
            except BaseException:
                target.rename(source)
                raise
            return target.stem

    async def delete_config(self, script_id: str, name: str) -> None:
        async with self._editing(script_id) as (scripts, directory):
            path = _path(directory, name)
            accounts = [label for label, _ in _references(scripts, path.stem)]
            if accounts:
                raise ConfigReferencedError(accounts)
            path.unlink()
