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
"""BAAH 2.5.21 原生配置和编辑文档之间的转换。"""

from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    Field,
    NonNegativeInt,
    PositiveInt,
    field_validator,
    model_validator,
)

Server = Literal[
    "CN", "CN_BILI", "JP", "GLOBAL", "GLOBAL_EN", "PC_STEAM", "PC_STEAM_EN", "PC_EXE_JP"
]
SERVER_PRESETS = {
    "CN": {
        "pic_path": "./DATA/assets_cn",
        "activity_path": "com.RoamingStar.BlueArchive/com.tech.core.TechSplashActivity",
        "respond_y": 40,
    },
    "CN_BILI": {
        "pic_path": "./DATA/assets_cn",
        "activity_path": "com.RoamingStar.BlueArchive.bilibili/com.tech.core.TechSplashActivity",
        "respond_y": 40,
    },
    "JP": {
        "pic_path": "./DATA/assets_jp",
        "activity_path": "com.YostarJP.BlueArchive/com.yostarjp.bluearchive.MxUnityPlayerActivity",
        "respond_y": 40,
    },
    "GLOBAL": {
        "pic_path": "./DATA/assets",
        "activity_path": "com.nexon.bluearchive/.MxUnityPlayerActivity",
        "respond_y": 40,
    },
    "GLOBAL_EN": {
        "pic_path": "./DATA/assets_global_en",
        "activity_path": "com.nexon.bluearchive/.MxUnityPlayerActivity",
        "respond_y": 40,
    },
    "PC_STEAM": {
        "pic_path": "./DATA/assets",
        "activity_path": "Blue Archive/BlueArchive.exe",
        "respond_y": 20,
    },
    "PC_STEAM_EN": {
        "pic_path": "./DATA/assets_global_en",
        "activity_path": "Blue Archive/BlueArchive.exe",
        "respond_y": 20,
    },
    "PC_EXE_JP": {
        "pic_path": "./DATA/assets_jp",
        "activity_path": "ブルーアーカイブ/BlueArchive.exe",
        "respond_y": 10,
    },
}
# 与 BAAH settingMaps.py 的反向映射一致，共用入口时取最后一个区服。
ACTIVITY_TO_SERVER = {
    SERVER_PRESETS[server]["activity_path"]: server
    for server in (
        "JP",
        "GLOBAL_EN",
        "GLOBAL",
        "CN",
        "CN_BILI",
        "PC_STEAM",
        "PC_STEAM_EN",
        "PC_EXE_JP",
    )
}
TASK_NAMES = "登录游戏 长期签到 清momotalk 咖啡馆 咖啡馆只摸头 课程表 社团 制造 商店 每日免费奖励 购买AP 悬赏通缉 特殊任务 学园交流会 战术测试 战术大赛 困难关卡 活动关卡 推活动关卡剧情和推图 活动一览 总力战 大决战 每日任务 邮件 普通关卡 一键扫荡 普通推图 困难推图 主线剧情 主线剧情第二部 短篇剧情 支线剧情 挑战任务 战斗通行证 自定义任务".split()


class Task(BaseModel):
    name: str = Field(min_length=1)
    enabled: bool


class Pipeline(BaseModel):
    tasks: list[Task]


class TaskGroup(BaseModel):
    pipelines: list[Pipeline] = Field(min_length=1)
    active_index: NonNegativeInt

    @model_validator(mode="after")
    def check_index(self) -> Self:
        if self.active_index >= len(self.pipelines):
            raise ValueError("激活流程编号超出范围")
        return self


class Raid(BaseModel):
    stage: int
    times: int
    enabled: bool

    @field_validator("stage")
    @classmethod
    def nonzero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("关卡不能为 0")
        return value


class OneClickRaid(Raid):
    stage: int = Field(ge=1, le=7)


class AreaRaid(Raid):
    area: PositiveInt


class Shop(BaseModel):
    enabled: bool
    buy_all: bool
    refresh_times: int = Field(ge=0, le=3)
    rows: list[Annotated[list[bool], Field(min_length=4, max_length=4)]] = Field(
        min_length=1
    )


Difficulty = Annotated[int, Field(ge=1, le=8)]
GrandDifficulty = Annotated[int, Field(ge=1, le=7)]
Room = Annotated[int, Field(ge=1, le=9)]


class BaahEditorConfig(BaseModel):
    server_type: Server
    lock_server_to_respond_y: bool
    special_event_only: bool
    exchange_event_only: bool
    normal_event_only: bool
    hard_event_only: bool
    event_auto_story: bool
    event_auto_quest: bool
    event_auto_team: bool
    event_raise_error: bool
    one_click_only_event: bool
    one_click_only_normal_triple: bool
    one_click_only_hard_triple: bool
    buy_ap_max_price: NonNegativeInt
    buy_ap_add_times: NonNegativeInt
    cafe_collect: bool
    cafe_touch: bool
    cafe_touch_way_diff: bool
    cafe_camera_full: bool
    cafe1_invite_seq: NonNegativeInt
    cafe2_invite_seq: NonNegativeInt
    cafe1_buy_invite_ticket: bool
    cafe2_buy_invite_ticket: bool
    cafe1_buy_invite_seq: NonNegativeInt
    cafe2_buy_invite_seq: NonNegativeInt
    cafe_invite_same_name_delay: bool
    cafe_invite_same_name_delay_reverse: bool
    smart_timetable: bool
    timetable_weight_reward: float
    timetable_weight_heart: float
    timetable_weight_lock: float
    craft_times: NonNegativeInt
    craft_use_quick: bool
    contest_level_priority: int
    contest_rank_priority: int
    assault_level: Difficulty
    assault_auto_team: bool
    assault_no_team_except: bool
    grand_assault_left_level: GrandDifficulty
    grand_assault_middle_level: GrandDifficulty
    grand_assault_right_level: GrandDifficulty
    grand_assault_no_fight: bool
    grand_assault_no_team_except: bool
    timetable_task: list[list[Room]]

    task_order_group: TaskGroup
    wanted: list[list[AreaRaid]]
    special: list[list[AreaRaid]]
    exchange: list[list[AreaRaid]]
    normal: list[list[AreaRaid]]
    hard: list[list[AreaRaid]]
    event: list[list[Raid]]
    one_click_raid: list[list[OneClickRaid]]
    shop_normal: Shop
    shop_contest: Shop

    @field_validator("timetable_task")
    @classmethod
    def order_rooms(cls, schools: list[list[int]]) -> list[list[int]]:
        return [sorted(set(rooms)) for rooms in schools]


# BAAH 历史拼写属于磁盘协议。
SETTINGS = {
    "lock_server_to_respond_y": ("LOCK_SERVER_TO_RESPOND_Y", True),
    "special_event_only": ("SPEICAL_EVENT_STATUS", False),
    "exchange_event_only": ("EXCHANGE_EVENT_STATUS", False),
    "normal_event_only": ("NORMAL_QUEST_EVENT_STATUS", False),
    "hard_event_only": ("HARD_QUEST_EVENT_STATUS", False),
    "event_auto_story": ("AUTO_EVENT_STORY_PUSH", False),
    "event_auto_quest": ("AUTO_PUSH_EVENT_QUEST", True),
    "event_auto_team": ("ACTIVITY_AUTO_TEAM", False),
    "event_raise_error": ("RAISE_ERROR_IF_CANNOT_PUSH_EVENT_QUEST", True),
    "one_click_only_event": ("DO_ONE_CLICK_RAID_ONLY_DURING_EVENT", False),
    "one_click_only_normal_triple": (
        "DO_ONE_CLICK_RAID_ONLY_DURING_NORMAL_TRIPLE",
        False,
    ),
    "one_click_only_hard_triple": ("DO_ONE_CLICK_RAID_ONLY_DURING_HARD_TRIPLE", False),
    "buy_ap_max_price": ("BUY_AP_MAX_PRICE", 30),
    "buy_ap_add_times": ("BUY_AP_ADD_TIMES", 1),
    "cafe_collect": ("CAFE_COLLECT", True),
    "cafe_touch": ("CAFE_TOUCH", True),
    "cafe_touch_way_diff": ("CAFE_TOUCH_WAY_DIFF", True),
    "cafe_camera_full": ("CAFE_CAMERA_FULL", True),
    "cafe1_invite_seq": ("CAFE1_INVITE_SEQ", 1),
    "cafe2_invite_seq": ("CAFE2_INVITE_SEQ", 2),
    "cafe1_buy_invite_ticket": ("CAFE1_BUY_INVITE_TICKET", False),
    "cafe2_buy_invite_ticket": ("CAFE2_BUY_INVITE_TICKET", False),
    "cafe1_buy_invite_seq": ("CAFE1_BUY_INVITE_SEQ", 3),
    "cafe2_buy_invite_seq": ("CAFE2_BUY_INVITE_SEQ", 4),
    "cafe_invite_same_name_delay": ("CAFE_INVITE_SAME_NAME_DELAY", False),
    "cafe_invite_same_name_delay_reverse": (
        "CAFE_INVITE_SAME_NAME_DELAY_REVERSE",
        False,
    ),
    "smart_timetable": ("SMART_TIMETABLE", True),
    "timetable_weight_reward": ("TIMETABLE_WEIGHT_OF_REWARD", 10),
    "timetable_weight_heart": ("TIMETABLE_WEIGHT_OF_HEART", 20),
    "timetable_weight_lock": ("TIMETABLE_WEIGHT_OF_LOCK", 10),
    "craft_times": ("CRAFT_TIMES", 1),
    "craft_use_quick": ("CRAFT_USE_QUICK", False),
    "contest_level_priority": ("CONTEST_LEVEL_PRIORITY", 10),
    "contest_rank_priority": ("CONTEST_RANK_PRIORITY", 10),
    "assault_level": ("AUTO_ASSAULT_LEVEL", 4),
    "assault_auto_team": ("IS_AUTO_ASSAULT_AUTO_TEAM", False),
    "assault_no_team_except": ("ASSAULT_NO_TEAM_EXCEPT", True),
    "grand_assault_left_level": ("AUTO_GRAND_ASSAULT_LEFT_LEVEL", 4),
    "grand_assault_middle_level": ("AUTO_GRAND_ASSAULT_MIDDLE_LEVEL", 4),
    "grand_assault_right_level": ("AUTO_GRAND_ASSAULT_RIGHT_LEVEL", 4),
    "grand_assault_no_fight": ("GRAND_ASSAULT_NO_FIGHT", False),
    "grand_assault_no_team_except": ("GRAND_ASSAULT_NO_TEAM_EXCEPT", True),
    "timetable_task": ("TIMETABLE_TASK", []),
}
AREA_RAIDS = {
    "wanted": "WANTED_HIGHEST_LEVEL",
    "special": "SPECIAL_HIGHTEST_LEVEL",
    "exchange": "EXCHANGE_HIGHEST_LEVEL",
    "normal": "NORMAL",
    "hard": "HARD",
}
RAIDS = {"event": "EVENT_QUEST_LEVEL", "one_click_raid": "ONE_CLICK_RAID"}


def _task_group(raw):
    group = raw.get("TASK_ORDER_GROUP", {})
    pipelines = group.get("ALL_PIPELINES") or [
        {
            "TASK_PIPELINE": raw.get("TASK_ORDER", []),
            "TASK_ONOFF": raw.get("TASK_ACTIVATE", []),
        }
    ]
    result = []
    for p in pipelines:
        names = p["TASK_PIPELINE"]
        flags = p.get("TASK_ONOFF", [])
        result.append(
            Pipeline(
                tasks=[
                    Task(name=name, enabled=flags[i] if i < len(flags) else True)
                    for i, name in enumerate(names)
                ]
            )
        )
    return TaskGroup(pipelines=result, active_index=group.get("ACTIVATE_IND", 0))


def _shop(raw, key):
    rows = []
    for items in raw.get(key, []) or [[] for _ in range(6)]:
        row = [False] * 4
        for item in items:
            col, enabled = (item, True) if isinstance(item, int) else item
            if not 1 <= col <= 4:
                raise ValueError(f"{key} 列号应为 1 至 4")
            row[col - 1] = enabled
        rows.append(row)
    return Shop(
        enabled=raw.get(key + "_SWITCH", True),
        buy_all=raw.get(key + "_BUYALL", False),
        refresh_times=raw.get(key + "_REFRESH_TIME", 0),
        rows=rows,
    )


def _days(days, columns):
    def parse(row):
        if len(row) == len(columns) - 1:
            row = [*row, True]
        return dict(zip(columns, row, strict=True))

    return [[parse(row) for row in day] for day in days]


def _resolve_server(raw: dict[str, Any]) -> str:
    if "SERVER_TYPE" not in raw:
        return ACTIVITY_TO_SERVER.get(raw.get("ACTIVITY_PATH"), "GLOBAL")
    server = raw["SERVER_TYPE"]
    return (
        "PC_" + server
        if isinstance(server, str) and server.startswith("STEAM")
        else server
    )


def normalize_baah_config(raw: dict[str, Any]) -> BaahEditorConfig:
    values = {name: raw.get(key, default) for name, (key, default) in SETTINGS.items()}
    try:
        for name, key in AREA_RAIDS.items():
            values[name] = _days(
                raw.get(key, []), ("area", "stage", "times", "enabled")
            )
        for name, key in RAIDS.items():
            values[name] = _days(raw.get(key, []), ("stage", "times", "enabled"))
        return BaahEditorConfig(
            **values,
            server_type=_resolve_server(raw),
            task_order_group=_task_group(raw),
            shop_normal=_shop(raw, "SHOP_NORMAL"),
            shop_contest=_shop(raw, "SHOP_CONTEST"),
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"BAAH 配置结构错误: {exc}") from exc


def merge_baah_config(raw: dict[str, Any], doc: BaahEditorConfig) -> dict[str, Any]:
    out = raw.copy()
    for name, (key, _) in SETTINGS.items():
        out[key] = getattr(doc, name)
    out["SERVER_TYPE"] = doc.server_type
    preset = SERVER_PRESETS[doc.server_type]
    if _resolve_server(raw) != doc.server_type:
        out.update(PIC_PATH=preset["pic_path"], ACTIVITY_PATH=preset["activity_path"])
    if doc.lock_server_to_respond_y:
        out["RESPOND_Y"] = preset["respond_y"]

    group = doc.task_order_group
    previous = raw.get("TASK_ORDER_GROUP", {}).get("ALL_PIPELINES", [])
    pipelines = [
        {
            **(previous[i] if i < len(previous) else {}),
            "TASK_PIPELINE": [t.name for t in p.tasks],
            "TASK_ONOFF": [t.enabled for t in p.tasks],
        }
        for i, p in enumerate(group.pipelines)
    ]
    out["TASK_ORDER_GROUP"] = {
        **raw.get("TASK_ORDER_GROUP", {}),
        "ALL_PIPELINES": pipelines,
        "ACTIVATE_IND": group.active_index,
    }
    active = pipelines[group.active_index]
    out["TASK_ORDER"] = active["TASK_PIPELINE"]
    out["TASK_ACTIVATE"] = active["TASK_ONOFF"]

    for name, key in AREA_RAIDS.items():
        out[key] = [
            [[r.area, r.stage, r.times, r.enabled] for r in day]
            for day in getattr(doc, name)
        ]
    for name, key in RAIDS.items():
        out[key] = [
            [[r.stage, r.times, r.enabled] for r in day] for day in getattr(doc, name)
        ]
    for key, shop in (
        ("SHOP_NORMAL", doc.shop_normal),
        ("SHOP_CONTEST", doc.shop_contest),
    ):
        out[key] = [[[i, buy] for i, buy in enumerate(row, 1)] for row in shop.rows]
        out[key + "_SWITCH"] = shop.enabled
        out[key + "_BUYALL"] = shop.buy_all
        out[key + "_REFRESH_TIME"] = shop.refresh_times
    return out
