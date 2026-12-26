#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of AUTO-MAS.

#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.

#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com

"""BAAH 推送日志采集参数（log_box 实例的喂参方）

BAAH 专项作为 log_box 的一个实例：本模块只提供参数（规则与后置处理器），
文本内核只匹配规则和执行处理器；读取、账号归属和交付由专项负责。

BAAH 的运行日志没有需要翻译的文本，也不挂前置处理器，匹配与提取都作用于
日志原文。任务节点由真实任务开始、结束及条件告警等行刻画，节点名
就是任务名（EnterGame / Loginin / PostAllTask 等）。

规则说明：

- ``执行任务<任务名>``：任务开始执行，作为开始标记（默认成功）
- ``任务<任务名>执行结束``：任务正常结束，明确成功
- ``任务<任务名>执行前条件不成立或超时，跳过此任务``：执行条件不成立，任务被跳过

- 任务后置条件不成立或超时：该任务未成功，可能恢复到主页后继续下一项

任务内抛出异常会直接终止整个运行，由顶层异常处理
输出一行 ``运行出错: <原因>``，因此这里只采集这个整体失败信号，再由
``baah_resolve`` 把失败归属到终止时仍在执行的任务上。

中文、英文任务日志均按 BAAH 原文匹配；英文规则校验原生日志级别和整行，避免将 INFO 转述当作错误。上游若改动这些日志文案，规则需同步
核对。
"""

import re

from auto_mas_core.host.utils import LOG_TYPE_NORMAL

## BAAH 的任务目录名由字母、数字与下划线组成，用它把任务名从整行里切出来。
## 只截取任务名本身，整行中排在它后面的其它文本不会被带进节点名
_TASK_NAME = r"[A-Za-z0-9_]+"
# BAAH log_utils.format_msg：版本号可能带预发布后缀，之后是分:秒和级别。
_LOG_PREFIX = r"^\S+ - \d{2}:\d{2} - "

## 整体运行失败的标记文本：与节点标记分开表示，由 baah_resolve 决定归属到
## 哪个任务节点，或在没有任务在执行时直接作为节点输出
_ERROR_MARK = "❌ 运行出错: "
_POSTCONDITION_MARK = "❌ 后置条件不成立或超时"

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
]

## 状态优先级：失败 > 取消 > 跳过 > 成功
_STATUS_RANK = {"✅ 成功": 1, "⏭ 跳过": 2, "⏹ 已取消": 3, "❌ 失败": 4}


def baah_resolve(
    results: list[tuple[str, str, float | None]],
    *,
    cancelled: bool = False,
) -> list[tuple[str, str, float | None]]:
    """后处理：按任务节点解析最终状态（失败 > 取消 > 跳过 > 成功）

    输入/输出均为 ``(log_type, text, ts)`` 元组（与 log_box ``_PostProcessor``
    契约一致），日志类型与采集时间戳随元组一并保留。规则产出裸任务名
    （任务开始，默认成功）、成功、跳过、后置条件失败以及整体运行失败标记。
    同一节点多次出现保留最高优先级状态，节点顺序与
    时间戳都按最后一次出现排列——BAAH 会把同一任务重跑多次，报告呈现的应当是
    最后一次的流程顺序。

    BAAH 的任务是嵌套执行的（例如 InCafe 会拉起 CollectPower、ScrollSelect 等
    子任务），开始与结束标记构成后进先出的配对，这里用栈跟踪「已开始、未结束」
    的任务：

    - 运行终止时仍留在栈里的任务都没跑完（运行出错、进程被强杀、日志静默超时），
      除主动取消且未记录运行错误外，标为失败；主动取消只标记仍在执行的任务；
    - 只有栈为空（如「未检测到游戏打开」，一个任务都没进去）时，才把上游给出的
      错误原因本身作为失败节点输出。
    """
    order: list[str] = []
    states: dict[str, tuple[int, str]] = {}
    ts_of: dict[str, float | None] = {}
    ## 「已开始、未结束」的任务栈，元素为 (任务名, 开始时间戳)
    running: list[tuple[str, float | None]] = []
    error_text: str | None = None
    error_ts: float | None = 0.0

    def _mark(status: str, node: str, ts: float | None, detail: str = "") -> None:
        rank = _STATUS_RANK[status]
        if node in states:
            order.remove(node)  # 移至末尾：保留最后一次出现顺序
        order.append(node)
        if rank >= states.get(node, (0, ""))[0]:
            states[node] = (rank, f"{status}: {node}{detail}")
            ts_of[node] = ts

    for _, text, ts in results:
        if text.startswith(_ERROR_MARK):
            error_text = text[len(_ERROR_MARK) :]
            error_ts = ts
            continue
        detail = ""
        matched = re.match(rf"^(✅ 成功|⏭ 跳过|{_POSTCONDITION_MARK}): (.*)$", text)
        if matched is not None:
            status, node = matched.group(1), matched.group(2)
            if status == _POSTCONDITION_MARK:
                # 后置条件已失败，后续返回主页成功也不等于本任务成功。
                status = "❌ 失败"
                detail = "（后置条件不成立或超时）"
            for index, (name, _) in enumerate(running):
                if name == node:
                    del running[index]  # 任务已结束或已跳过，离开执行中
                    break
        else:
            ## 裸任务名 = 开始标记：BAAH 的任务结束另有一行「任务X执行结束」，
            ## 默认按成功呈现，被中断的任务由下方的收尾判定覆盖为失败
            status, node = "✅ 成功", text
            running.append((node, ts))
        _mark(status, node, ts, detail)

    ## 收尾：栈中剩下的任务没有结束标记，说明运行在其执行途中终止。失败时间用
    ## 整体失败的时刻，未被判定为运行出错（进程被强杀、日志超时）时退回任务开始时刻
    interrupted_ts = error_ts if error_text is not None else 0.0
    interrupted_status = "⏹ 已取消" if cancelled and error_text is None else "❌ 失败"
    for node, started_at in running:
        _mark(interrupted_status, node, interrupted_ts or started_at)

    if error_text is not None and not running:
        _mark("❌ 失败", error_text, error_ts)

    ## 规则均为二元组，经文本管线 add_rule 后 log_type 恒为 LOG_TYPE_NORMAL；
    ## 节点级失败由文本「❌ 失败:」体现，不依赖逐条类型过滤，故直接输出普通
    return [(LOG_TYPE_NORMAL, states[node][1], ts_of[node]) for node in order]
