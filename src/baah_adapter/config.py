"""BAAH 托管与账号配置，接手内置专项的旧配置和账号索引。"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Annotated, Any, Literal

from auto_mas_core import (
    Config,
    Plugin,
    PluginError,
    ScriptEntry,
    TagItem,
    Trigger,
    UserEntry,
    trigger,
    trigger_field,
    ui_visibility,
)
from auto_mas_core.host.config import (
    ConfigCollection,
    ConfigGroup,
    DeclarativeBlock,
    HostBlock,
    PluginBlock,
    UiHintsMap,
    UiVisibility,
    Virtual,
    collection,
    encrypted,
    legacy,
    tz,
    ui,
    virtual_field,
)
from auto_mas_core.host.config_types import (
    STANDARD_BLOCKED_DIRS,
    WindowsNameString,
    path_policy,
)
from auto_mas_core.host.models_config_queue import Webhook
from auto_mas_core.host.models_config_shared import (
    none_as,
)
from auto_mas_core.host.utils import UTC4
from pydantic import (
    Field,
    model_validator,
)

BAAHInstallPath = Annotated[
    Path | None,
    path_policy(kind="file", extensions=(".exe",), blocked_dirs=STANDARD_BLOCKED_DIRS),
]


def _tag_proxy(config: Any, label: str = "日常", tz: tzinfo = UTC4) -> dict[str, str]:
    if (
        config.data.last_proxy_date.astimezone(tz).date() == datetime.now(tz=tz).date()
        and config.data.proxy_times > 0
    ):
        return {"text": f"{label}：已代理{config.data.proxy_times}次", "color": "green"}
    return {"text": f"{label}：未代理", "color": "orange"}


def _tag_remained_days(config: Any) -> dict[str, str]:
    remained_day = config.info.remained_day
    if remained_day == -1:
        tag_color = "default"
    elif remained_day == 0:
        tag_color = "red"
    elif remained_day <= 3:
        tag_color = "orange"
    elif remained_day <= 7:
        tag_color = "yellow"
    elif remained_day <= 30:
        tag_color = "blue"
    else:
        tag_color = "green"
    return {
        "text": (
            f"剩余天数：{remained_day}天" if remained_day >= 0 else "剩余天数：无期限"
        ),
        "color": tag_color,
    }


def _tag_notes(config: Any) -> dict[str, str]:
    notes = config.info.notes
    return {
        "text": f"备注：{notes}" if len(notes) <= 20 else f"备注：{notes[:20]}...",
        "color": "default",
    }


class BAAHUserConfig(UserEntry):
    "BAAH 账号配置"

    ui_blocks = (
        HostBlock("config_restore"),
        PluginBlock("account", fallback_groups=("info", "data")),
        HostBlock("game_binding"),
        DeclarativeBlock(("notify",)),
        HostBlock("webhooks"),
    )

    class DataFields(ConfigGroup):
        last_proxy_date: Annotated[
            datetime,
            tz(UTC4),
            ui(format="date"),
            legacy(group="Data", name="LastProxyDate"),
        ] = Field(
            default_factory=lambda: datetime(2000, 1, 1, tzinfo=UTC4),
            description="上次代理日期",
        )
        proxy_times: Annotated[
            int, Field(ge=0, le=9999), legacy(group="Data", name="ProxyTimes")
        ] = Field(default=0, description="代理次数")

    data: DataFields = Field(default_factory=DataFields)

    @model_validator(mode="before")
    @classmethod
    def _prepare_input(cls, value):
        """旧版同时保存了基类默认值和专项设置，读取专项实际使用的值。"""
        if isinstance(value, dict) and ("Info" in value or "Notify" in value):
            value = dict(value)
            if isinstance(value.get("Info"), dict) and isinstance(
                value.get("info"), dict
            ):
                metadata = dict(value["info"])
                # 旧基类写入的 shared 默认值并不对应 BAAH 的原生配置。
                metadata.pop("mode", None)
                if "IfQuickConfig" in value["Info"]:
                    metadata.pop("if_quick_config", None)
                value["info"] = metadata
            if "Notify" in value:
                value.pop("notify", None)
        return super()._prepare_input(value)

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        await super()._activate_from_payload(
            type(self)._prepare_input(payload), regenerate_uuids=regenerate_uuids
        )

    class InfoFields(UserEntry.Info):
        config_path: Virtual[str] = None
        name: Annotated[WindowsNameString, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新账号", description="账号名称"
        )
        notes: Annotated[
            str, legacy(group="Info", name="Notes"), ui(widget="textarea")
        ] = Field(default_factory=lambda: "无", description="备注")
        remained_day: Annotated[
            int,
            Field(ge=-1, le=9999),
            none_as(-1),
            legacy(group="Info", name="RemainedDay"),
        ] = Field(default_factory=lambda: -1, description="剩余天数")
        enabled: Annotated[bool, legacy(group="Info", name="Status")] = Field(
            default_factory=lambda: True, description="是否启用"
        )
        activity_line_type: Annotated[
            Literal["JP", "Globle", "CN"], legacy(group="Info", name="ActivityLineType")
        ] = Field(
            default="CN",
            description="仅用于 MAS 活动日历提醒的服务器，不参与 BAAH 扫荡或任务编排",
        )
        config_name: Annotated[str, legacy(group="Info", name="ConfigName")] = Field(
            default_factory=lambda: "",
            description="默认使用的 BAAH 配置文件名（BAAH_CONFIGS 目录下的文件名，不含 .json 后缀）",
        )
        if_quick_config: Annotated[
            bool,
            legacy(group="Info", name="IfQuickConfig"),
            ui(visibility=UiVisibility.HIDE),
        ] = Field(
            default_factory=lambda: True,
            description="兼容字段；BAAH 运行不消费此开关，运行期写入仅由配置托管开关决定",
        )
        mode: Annotated[Literal["native"], ui(visibility=UiVisibility.HIDE)] = "native"

    info: InfoFields = Field(default_factory=InfoFields)

    class NotifyFields(UserEntry.Notify):
        if_send_statistic: Annotated[
            bool,
            legacy(group="Notify", name="IfSendStatistic"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default_factory=lambda: False, description="是否发送统计信息")

    notify: NotifyFields = Field(default_factory=NotifyFields)
    custom_webhooks: Annotated[
        ConfigCollection[Webhook], legacy(group="", name="Notify_CustomWebhooks")
    ] = collection(Webhook)

    @virtual_field("info.config_path")
    def plugin_config_path(self):
        users = self.parent
        script = users.parent if users is not None else None
        return str(Config.data_path / str(script.uid) / str(self.uid)) if script else ""

    @virtual_field("ui.hints")
    def _get_ui_hints(self) -> UiHintsMap:
        hints = super()._get_ui_hints()
        for hint in hints["data"]:
            hint["editable"] = False
        return hints

    def getTags(self) -> list[dict[str, str]]:
        """生成账号在托管列表和编辑页使用的任务、剩余天数与备注标签。"""
        tags = [_tag_proxy(self, "任务"), _tag_remained_days(self), _tag_notes(self)]
        return tags

    @virtual_field("info.tags")
    def compute_tags(self) -> list[TagItem]:
        try:
            return [TagItem(**item) for item in self.getTags()]
        except Exception as exc:
            return [TagItem(text=str(exc), color="red")]


class BAAHConfig(ScriptEntry):
    "BAAH 配置"

    class UpdateFields(ConfigGroup):
        takeover_enabled: Annotated[
            bool, legacy(group="Update", name="TakeoverEnabled")
        ] = Field(
            default=False,
            description="运行前由 MAS 下载校验并安装 BAAH 官方更新包，普通下载失败后沿用当前安装",
        )
        channel: Annotated[
            Literal["stable", "beta"], legacy(group="Update", name="Channel")
        ] = Field(default="stable", description="BAAH 更新通道")
        mirror_chyan_cdk: Annotated[
            str, encrypted(), legacy(group="Update", name="MirrorChyanCDK")
        ] = Field(
            default="",
            description="BAAH Mirror 酱 CDK，留空使用全局 CDK，无 CDK 使用 GitHub",
        )

    updates: UpdateFields = Field(default_factory=UpdateFields)

    ui_blocks = (
        DeclarativeBlock(("info",)),
        HostBlock("game_binding"),
        DeclarativeBlock(("script", "run", "updates")),
        PluginBlock("configs"),
    )

    class InfoFields(ScriptEntry.Info):
        name: Annotated[str, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新 BAAH 托管", description="托管名称"
        )

    info: InfoFields = Field(default_factory=InfoFields)

    class RunFields(ConfigGroup):
        hard_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="HardTimeLimit"),
        ] = Field(
            default_factory=lambda: 120,
            description="单账号运行总时限（分钟），包含等待和全部重试",
        )

        run_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="RunTimeLimit"),
        ] = Field(
            default_factory=lambda: 60,
            description="运行时间限制（分钟）",
        )

        run_times_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="RunTimesLimit"),
        ] = Field(default_factory=lambda: 2, description="运行次数限制")

        failure_replay_enabled: Annotated[
            bool, ui(span=8), legacy(group="Run", name="failure_replay_enabled")
        ] = Field(default=False, description="OBS 失败回放")

    run: RunFields = Field(default_factory=RunFields)

    @ui_visibility("run.failure_replay_enabled")
    def _failure_replay_visibility(self) -> UiVisibility:
        return (
            UiVisibility.SHOW
            if Plugin.services.get("obs.save_replay") is not None
            else UiVisibility.HIDE
        )

    class ScriptFields(ConfigGroup):
        baah_path: Annotated[
            BAAHInstallPath,
            legacy(group="Script", name="BAAHPath"),
            ui(action_ref="script.find_installation"),
        ] = Field(
            default_factory=lambda: None,
            description="BAAH 主程序路径；程序目录、配置目录与日志目录都从它派生",
        )

        find_installation: Trigger = trigger(
            timeout=30, description="查找本机正在运行或已有快捷方式的 BAAH"
        )

        if_manage_config: Annotated[
            bool, legacy(group="Script", name="IfManageConfig")
        ] = Field(
            default_factory=lambda: True,
            description="是否由本软件托管运行所需的关键配置项",
        )

        push_log_enabled: Annotated[
            bool, legacy(group="Script", name="PushLogEnabled")
        ] = Field(
            default_factory=lambda: True,
            description="是否在任务报告中展示 BAAH 的任务节点详情",
        )

    script: ScriptFields = Field(default_factory=ScriptFields)
    users: ConfigCollection[BAAHUserConfig] = collection(BAAHUserConfig)

    @trigger_field("script.find_installation")
    async def _find_installation(self) -> None:
        from .discovery import discover_installations

        candidates = await asyncio.to_thread(discover_installations)
        if not candidates:
            raise PluginError("未找到正在运行或已有快捷方式的 BAAH，请手动选择主程序。")
        current = self.script.baah_path
        if len(candidates) == 1:
            path = candidates[0]
            if current is None:
                self.script.baah_path = path
                await self.commit()
                return
            if os.path.normcase(str(current)) == os.path.normcase(str(path)):
                return
        choices = "；".join(str(path) for path in candidates)
        raise PluginError(
            f"已找到 {len(candidates)} 个 BAAH 主程序：{choices}。"
            "未更改原路径，请手动选择所需主程序。"
        )

    @virtual_field("ui.hints")
    def _get_ui_hints(self) -> UiHintsMap:
        hints = super()._get_ui_hints()
        for hint in hints["info"]:
            hint.pop("description", None)
        for hint in hints["updates"]:
            if hint["field"] == "channel":
                hint.pop("description", None)
            if (
                hint["field"] == "mirror_chyan_cdk"
                and not self.updates.takeover_enabled
            ):
                hint["editable"] = False
        return hints

    @classmethod
    def normalize_payload(cls, document: dict[str, Any]) -> dict[str, Any]:
        """接手内置托管的账号集合与旧版子集合索引。"""
        data = dict(document)
        if "UserData" in data:
            data.setdefault("users", data.pop("UserData"))
        sub = data.get("SubConfigsInfo")
        if isinstance(sub, dict) and "UserData" in sub:
            sub = dict(sub)
            sub.setdefault("users", sub.pop("UserData"))
            data["SubConfigsInfo"] = sub
        return data

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        await super()._activate_from_payload(
            self.normalize_payload(payload), regenerate_uuids=regenerate_uuids
        )
