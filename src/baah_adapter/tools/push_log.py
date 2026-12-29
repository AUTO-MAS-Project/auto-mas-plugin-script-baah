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

"""BAAH 推送日志采集参数（log_box 实例的喂参方）

BAAH 专项作为 log_box 的一个实例：本模块只提供参数（规则与后置处理器），
文本内核只匹配规则和执行处理器；读取、账号归属和交付由专项负责。

从中英文原始日志提取任务开始、正常结束、前置条件跳过、后置条件失败和整体
运行错误。报告按顶层功能汇总，未知任务保留原名。英文异常只翻译手动更新提示，
其余统一提示查看运行日志，避免转发异常中的敏感信息。

后置条件失败时 BAAH 会尝试返回主页，无论能否恢复都不会输出该任务的结束行。
因此用后置条件警告结束对应任务，避免后续功能被误判为它的子任务。
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta

from auto_mas_core.host.utils import LOG_TYPE_NORMAL, log_box

BAAH_TASK_NAME_MAP: dict[str, str] = {
    # 一级任务
    "EnterGame": "登录游戏",
    "Attendance": "长期签到",
    "InMomotalk": "清 Momotalk",
    "InCafe": "咖啡馆",
    "InTimeTable": "课程表",
    "InClub": "社团",
    "InCraft": "制造",
    "InShop": "商店",
    "InFreeAward": "每日免费奖励",
    "BuyAP": "购买体力",
    "InWanted": "悬赏通缉",
    "InSpecial": "特殊任务",
    "InExchange": "学园交流会",
    "InExam": "战术测试",
    "InContest": "战术大赛",
    "AutoAssault": "总力战",
    "AutoGrandAssault": "大决战",
    "InEvent": "活动关卡",
    "InEventRecap": "活动一览",
    "InBattlePass": "战斗通行证",
    "CollectDailyRewards": "每日任务",
    "CollectMails": "邮件",
    "InQuest": "关卡扫荡",
    "InQuest:NormalQuest": "关卡扫荡（普通关）",
    "InQuest:HardQuest": "关卡扫荡（困难关）",
    "AutoStory": "自动剧情",
    "SolveChallenge": "挑战任务",
    "UserTask": "自定义任务",
    "PostAllTask": "资源统计",
    # 子任务
    "Loginin": "登录账号",
    "CloseInform": "关闭公告",
    "CloseStuEvent": "关闭活动弹窗",
    "GameUpdate": "游戏更新",
    "CollectPower": "咖啡馆领取体力",
    "TouchHead": "咖啡馆摸头",
    "InviteStudent": "咖啡馆邀请学生",
    "BuyTicket": "购买邀请券",
    "NormalQuest": "普通关卡",
    "HardQuest": "困难关卡",
    "OneClickQuest": "一键扫荡",
    "PushQuest": "主线推图",
    "NormalItems": "普通商店购买",
    "ContestItems": "竞技场商店购买",
    "BuyItems": "商店购买",
    "EventStory": "活动剧情",
    "EventQuest": "活动推图",
    "ExchangeItem": "活动兑换",
    "RollAward": "活动抽奖",
    "PushLevel": "活动推关",
    "CollectAssaultReward": "领取总力战奖励",
    "CollectGrandAssaultReward": "领取大决战奖励",
    "LocationSelect": "选择课程表地点",
    "SmartSelect": "智能选择课程表",
    "RunWantedFight": "悬赏通缉扫荡",
    "RunSpecialFight": "特殊任务扫荡",
    "RunExchangeFight": "学园交流会扫荡",
    "SolveMain": "主线剧情",
    "SolveShortOrSide": "短篇/支线剧情",
    "RaidQuest": "扫荡关卡",
    "FightQuest": "战斗关卡",
    "GridQuest": "走格子关卡",
    "ScrollSelect": "列表滚动选择",
    "SmartScrollSelect": "智能滚动选择",
    "SkipStory": "跳过剧情",
    "ExecCode": "执行自定义代码",
}

## BAAH 的任务目录名由字母、数字与下划线组成，用它把任务名从整行里切出来。
## 只截取任务名本身，整行中排在它后面的其它文本不会被带进节点名
_TASK_NAME = r"[A-Za-z0-9_]+"
# BAAH log_utils.format_msg：版本号可能带预发布后缀，之后是分:秒和级别。
_LOG_PREFIX = r"^\S+ - \d{2}:\d{2} - "

## 整体运行失败的标记文本：与节点标记分开表示，由 baah_resolve 决定归属到
## 哪个任务节点，或在没有任务在执行时直接作为节点输出
_ERROR_MARK = "❌ 运行出错: "
_POSTCONDITION_MARK = "❌ 后置条件不成立或超时"
_ROUND_START_MARK = "轮次开始"

## 推送规则：(匹配正则, 提取表达式)。规则顺序敏感——log_box 对同一行只取首个
## 命中的规则，所以最具体的整体失败规则必须排在最前：失败原因里可能含任务名
## （真实日志中的「运行出错: 任务InCafe执行后条件不成立或超时，且无法正确
## 返回主页，程序退出」），排在任务规则之后会被任务正则当成普通节点行吞掉
BAAH_PUSH_RULES: list[tuple[str, str] | tuple[str, str, str, str]] = [
    # BAAH 2.5.21 的英文日志（Task.run / 顶层异常），错误规则优先。
    # 未知异常原文可能含账号、令牌等，不把它加入新增的英文推送规则。
    (
        rf"{_LOG_PREFIX}ERROR : Error occurred: New version detected, auto update is not enabled, please update manually$",
        rf'"{_ERROR_MARK}检测到新版本，未开启游戏包体更新，请手动更新"',
    ),
    (
        rf"{_LOG_PREFIX}ERROR : Error occurred: .+$",
        rf'"{_ERROR_MARK}BAAH 运行出错（详见运行日志）"',
    ),
    (
        rf"{_LOG_PREFIX}WARN : The condition before the task {_TASK_NAME} is not met or timed out, skip this task$",
        rf'"⏭ 跳过: " + $((?:The condition before the task )({_TASK_NAME})(?: is not met or timed out, skip this task)$)',
        LOG_TYPE_NORMAL,
        "baah.task_not_ready",
    ),
    (
        rf"{_LOG_PREFIX}WARN : The condition after the task {_TASK_NAME} is not met or timed out$",
        rf'"{_POSTCONDITION_MARK}: " + $((?:The condition after the task )({_TASK_NAME})(?: is not met or timed out)$)',
    ),
    (
        rf"{_LOG_PREFIX}INFO : Task {_TASK_NAME} execution completed$",
        rf'"✅ 成功: " + $((?:Task )({_TASK_NAME})(?: execution completed)$)',
    ),
    (
        rf"{_LOG_PREFIX}INFO : Run task {_TASK_NAME}$",
        rf"$((?:Run task )({_TASK_NAME})$)",
    ),
    # ── 整体运行失败（顶层异常，本次运行在执行某个任务的中途终止）──
    (r"运行出错: (.+)", rf'"{_ERROR_MARK}" + $((?:运行出错: )(.+))'),
    (
        rf"{_LOG_PREFIX}WARN : 任务{_TASK_NAME}执行后条件不成立或超时$",
        rf'"{_POSTCONDITION_MARK}: " + $((?:任务)({_TASK_NAME})(?:执行后条件不成立或超时)$)',
    ),
    # ── 任务跳过（执行条件不成立或超时）──
    (
        rf"任务{_TASK_NAME}执行前条件不成立或超时",
        rf'"⏭ 跳过: " + $((?:任务)({_TASK_NAME})(?:执行前条件不成立或超时))',
        LOG_TYPE_NORMAL,
        "baah.task_not_ready",
    ),
    # ── 任务正常结束 ──
    (
        rf"任务{_TASK_NAME}执行结束",
        rf'"✅ 成功: " + $((?:任务)({_TASK_NAME})(?:执行结束))',
    ),
    # ── 任务开始（裸任务名 = 开始标记，最终状态由 baah_resolve 解析）──
    (rf"执行任务{_TASK_NAME}", rf"$((?:执行任务)({_TASK_NAME}))"),
    (rf"{_LOG_PREFIX}INFO : 运行任务$", f'"{_ROUND_START_MARK}"'),
    (rf"{_LOG_PREFIX}INFO : start running tasks$", f'"{_ROUND_START_MARK}"'),
]

## 状态优先级：失败 > 取消 > 跳过 > 成功
_STATUS_RANK = {"✅ 成功": 1, "⏭ 跳过": 2, "⏹ 已取消": 3, "❌ 失败": 4}
_LINE_TIME_RE = re.compile(r"^\S+ - (\d{2}):(\d{2}) - ")


def iter_timestamped_lines(
    lines: Iterable[str], log_start_time: datetime
) -> Iterator[tuple[str, float]]:
    """首条取离采集起点最近的小时，后续允许整点附近十分钟内的日志乱序。"""
    hour = log_start_time.replace(minute=0, second=0, microsecond=0)
    prev_sec = log_start_time.minute * 60 + log_start_time.second
    first = True
    for line in lines:
        match = _LINE_TIME_RE.match(line)
        if not match:
            yield line, time.time()
            continue
        minute, second = map(int, match.groups())
        line_sec = minute * 60 + second
        delta = line_sec - prev_sec
        if delta < -1800:
            hour += timedelta(hours=1)
        elif delta > (1800 if first else 3000):
            hour -= timedelta(hours=1)
        first = False
        prev_sec = line_sec
        yield line, hour.replace(minute=minute, second=second).timestamp()


def format_statistics_details(entries: Iterable[log_box.LogEntry]) -> str:
    """将宿主节点转换为账号统计报告的逐行明细。"""
    lines = []
    for entry in entries:
        text = entry.text
        status, separator, node = text.partition(": ")
        if separator and status in _STATUS_RANK:
            label = status.split(" ", 1)[1]
            text = f"{label}：{node}"
        if entry.timestamp is not None:
            text = f"{datetime.fromtimestamp(entry.timestamp):%H:%M} -  {text}"
        lines.append(text)
    return "\n".join(lines)


def baah_resolve(
    results: list[tuple[str, str, float | None]],
    *,
    cancelled: bool = False,
) -> list[tuple[str, str, float | None]]:
    """按顶层功能汇总最终状态（失败 > 取消 > 跳过 > 成功）。

    输入/输出均为 ``(log_type, text, ts)`` 元组（与 log_box ``_PostProcessor``
    契约一致）。同一功能多次执行时，按最后出现的顺序排列，保留最高优先级
    状态及其最后一次时间戳。

    用栈跟踪嵌套任务，在顶层功能结束、跳过或中断时记录结果。外层结束时一并
    移除其子任务。BAAH 在同一日志中重跑时只保留已结算的结果，丢弃旧轮
    尚未闭合的任务和错误上下文。InQuest 按实际进入的普通关或困难关分别汇总。
    后置条件失败与正常结束一样出栈。子任务恢复后由外层结果决定状态，顶层
    失败则立即记录原因，紧随的返回主页错误归入同一节点。其他运行错误归入
    尚未结束的顶层功能，栈为空时直接报告错误原因。
    """
    order: list[str] = []
    states: dict[str, tuple[int, str]] = {}
    ts_of: dict[str, float | None] = {}
    ## 「已开始、未结束」的任务栈，元素为 (任务名, 开始时间戳)
    running: list[tuple[str, float | None]] = []
    top_key = ""
    post_failed_key: str | None = None
    error_text: str | None = None
    error_ts: float | None = 0.0

    def _mark(status: str, node: str, ts: float | None) -> None:
        name = BAAH_TASK_NAME_MAP.get(node, node)
        if status == _POSTCONDITION_MARK:
            status = "❌ 失败"
            name += "（后置条件不成立或超时）"
        rank = _STATUS_RANK[status]
        if node in states:
            order.remove(node)  # 移至末尾：保留最后一次出现顺序
        order.append(node)
        if rank >= states.get(node, (0, ""))[0]:
            states[node] = (rank, f"{status}: {name}")
            ts_of[node] = ts

    for _, text, ts in results:
        if text == _ROUND_START_MARK:
            running.clear()
            top_key = ""
            post_failed_key = None
            error_text = None
            error_ts = 0.0
            continue
        if text.startswith(_ERROR_MARK):
            if post_failed_key is not None:
                if ts is not None:
                    ts_of[post_failed_key] = ts
                continue
            error_text = text[len(_ERROR_MARK) :]
            error_ts = ts
            continue
        post_failed_key = None
        matched = re.match(rf"^(✅ 成功|⏭ 跳过|{_POSTCONDITION_MARK}): (.*)$", text)
        if matched is None:
            if not running:
                top_key = text
            elif running[0][0] == "InQuest" and text in ("NormalQuest", "HardQuest"):
                top_key = f"InQuest:{text}"
            running.append((text, ts))
            continue

        status, node = matched.groups()
        if running:
            if status == "⏭ 跳过":
                continue
            for index in range(len(running) - 1, -1, -1):
                if running[index][0] == node:
                    del running[index:]
                    break
            if running:
                continue
            node = top_key
        _mark(status, node, ts)
        if status == _POSTCONDITION_MARK:
            post_failed_key = node

    if running:
        _, started_at = running[0]
        interrupted_status = (
            "⏹ 已取消" if cancelled and error_text is None else "❌ 失败"
        )
        _mark(interrupted_status, top_key, error_ts or started_at)
    elif error_text is not None:
        _mark("❌ 失败", error_text, error_ts)

    return [(LOG_TYPE_NORMAL, states[node][1], ts_of[node]) for node in order]
