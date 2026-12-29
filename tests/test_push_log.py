"""独立验证 BAAH 日志解析和统计明细，不启动宿主。"""

import runpy
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture(scope="module")
def push_log():
    path = Path(__file__).parents[1] / "src/baah_adapter/tools/push_log.py"
    utils = SimpleNamespace(LOG_TYPE_NORMAL="normal", log_box=SimpleNamespace())
    with patch.dict(sys.modules, {"auto_mas_core.host.utils": utils}):
        return SimpleNamespace(**runpy.run_path(str(path)))


def test_round_start_discards_unfinished_context_but_keeps_results(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "✅ 成功: Attendance", 1),
            ("normal", "EnterGame", 2),
            ("normal", "Loginin", 3),
            ("normal", "❌ 运行出错: 旧轮错误", 4),
            ("normal", push_log._ROUND_START_MARK, 5),
            ("normal", "EnterGame", 6),
            ("normal", "✅ 成功: EnterGame", 7),
            ("normal", "InCafe", 8),
            ("normal", "✅ 成功: InCafe", 9),
            ("normal", "⏭ 跳过: InContest", 10),
        ]
    ) == [
        ("normal", "✅ 成功: 长期签到", 1),
        ("normal", "✅ 成功: 登录游戏", 7),
        ("normal", "✅ 成功: 咖啡馆", 9),
        ("normal", "⏭ 跳过: 战术大赛", 10),
    ]


def test_round_start_breaks_postcondition_error_association(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "❌ 后置条件不成立或超时: InCafe", 1),
            ("normal", push_log._ROUND_START_MARK, 2),
            ("normal", "❌ 运行出错: 新轮错误", 3),
        ]
    ) == [
        ("normal", "❌ 失败: 咖啡馆（后置条件不成立或超时）", 1),
        ("normal", "❌ 失败: 新轮错误", 3),
    ]


def test_resolve_translates_after_matching_tasks(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "EnterGame", 1),
            ("normal", "Loginin", 2),
            ("normal", "✅ 成功: Loginin", 3),
            ("normal", "⏭ 跳过: CloseInform", 4),
            ("normal", "✅ 成功: EnterGame", 5),
            ("normal", "InCafe", 6),
            ("normal", "CollectPower", 7),
            ("normal", "✅ 成功: CollectPower", 8),
            ("normal", "TouchHead", 9),
            ("normal", "✅ 成功: TouchHead", 10),
            ("normal", "✅ 成功: InCafe", 11),
            ("normal", "⏭ 跳过: Test", 12),
        ]
    ) == [
        ("normal", "✅ 成功: 登录游戏", 5),
        ("normal", "✅ 成功: 咖啡馆", 11),
        ("normal", "⏭ 跳过: Test", 12),
    ]


@pytest.mark.parametrize(
    ("tail", "cancelled", "expected"),
    [
        (
            [("normal", "❌ 运行出错: 超时", 4)],
            False,
            ("normal", "❌ 失败: 学园交流会", 4),
        ),
        ([], True, ("normal", "⏹ 已取消: 学园交流会", 1)),
    ],
)
def test_interruption_marks_only_top_level(push_log, tail, cancelled, expected):
    results = [
        ("normal", "InExchange", 1),
        ("normal", "RunExchangeFight", 2),
        ("normal", "SmartScrollSelect", 3),
    ]
    assert push_log.baah_resolve(results + tail, cancelled=cancelled) == [expected]


def test_parent_end_closes_unfinished_children(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "InShop", 1),
            ("normal", "NormalItems", 2),
            ("normal", "BuyItems", 3),
            ("normal", "✅ 成功: InShop", 4),
            ("normal", "⏭ 跳过: InContest", 5),
            ("normal", "InQuest", 6),
            ("normal", "✅ 成功: InQuest", 7),
        ]
    ) == [
        ("normal", "✅ 成功: 商店", 4),
        ("normal", "⏭ 跳过: 战术大赛", 5),
        ("normal", "✅ 成功: 关卡扫荡", 7),
    ]


def test_quest_difficulties_are_reported_separately(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "InQuest", 1),
            ("normal", "HardQuest", 2),
            ("normal", "✅ 成功: HardQuest", 3),
            ("normal", "✅ 成功: InQuest", 4),
            ("normal", "InQuest", 5),
            ("normal", "NormalQuest", 6),
            ("normal", "✅ 成功: NormalQuest", 7),
            ("normal", "✅ 成功: InQuest", 8),
        ]
    ) == [
        ("normal", "✅ 成功: 关卡扫荡（困难关）", 4),
        ("normal", "✅ 成功: 关卡扫荡（普通关）", 8),
    ]


def test_quest_without_difficulty_keeps_generic_name(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "InQuest", 1),
            ("normal", "OneClickQuest", 2),
            ("normal", "✅ 成功: OneClickQuest", 3),
            ("normal", "✅ 成功: InQuest", 4),
        ]
    ) == [("normal", "✅ 成功: 关卡扫荡", 4)]


def test_quest_interruption_preserves_difficulty(push_log):
    results = [("normal", "InQuest", 1), ("normal", "HardQuest", 2)]
    assert push_log.baah_resolve(results + [("normal", "❌ 运行出错: 超时", 3)]) == [
        ("normal", "❌ 失败: 关卡扫荡（困难关）", 3)
    ]
    assert push_log.baah_resolve(results, cancelled=True) == [
        ("normal", "⏹ 已取消: 关卡扫荡（困难关）", 1)
    ]


@pytest.mark.parametrize(
    ("tail", "cancelled", "expected"),
    [
        ([], True, []),
        ([("normal", "InShop", 3)], True, [("normal", "⏹ 已取消: 商店", 3)]),
        (
            [("normal", "InShop", 3), ("normal", "✅ 成功: InShop", 4)],
            False,
            [("normal", "✅ 成功: 商店", 4)],
        ),
        (
            [("normal", "⏭ 跳过: InShop", 3), ("normal", "❌ 运行出错: 超时", 4)],
            False,
            [("normal", "⏭ 跳过: 商店", 3), ("normal", "❌ 失败: 超时", 4)],
        ),
    ],
)
def test_postcondition_failure_closes_top_level(push_log, tail, cancelled, expected):
    results = [
        ("normal", "InCafe", 1),
        ("normal", "❌ 后置条件不成立或超时: InCafe", 2),
    ]
    assert push_log.baah_resolve(results + tail, cancelled=cancelled) == [
        ("normal", "❌ 失败: 咖啡馆（后置条件不成立或超时）", 2),
        *expected,
    ]


def test_postcondition_failure_survives_successful_retry(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "InCafe", 1),
            ("normal", "❌ 后置条件不成立或超时: InCafe", 2),
            ("normal", "✅ 成功: InShop", 3),
            ("normal", "InCafe", 4),
            ("normal", "✅ 成功: InCafe", 5),
        ]
    ) == [
        ("normal", "✅ 成功: 商店", 3),
        ("normal", "❌ 失败: 咖啡馆（后置条件不成立或超时）", 2),
    ]


def test_quest_postcondition_failure_closes_unfinished_child(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "InQuest", 1),
            ("normal", "HardQuest", 2),
            ("normal", "❌ 后置条件不成立或超时: InQuest", 3),
            ("normal", "⏭ 跳过: InCafe", 4),
        ]
    ) == [
        ("normal", "❌ 失败: 关卡扫荡（困难关）（后置条件不成立或超时）", 3),
        ("normal", "⏭ 跳过: 咖啡馆", 4),
    ]


def test_nested_postcondition_failure_uses_parent_outcome(push_log):
    results = [
        ("normal", "InQuest", 1),
        ("normal", "HardQuest", 2),
        ("normal", "❌ 后置条件不成立或超时: HardQuest", 3),
    ]
    assert push_log.baah_resolve(results + [("normal", "✅ 成功: InQuest", 4)]) == [
        ("normal", "✅ 成功: 关卡扫荡（困难关）", 4)
    ]
    assert push_log.baah_resolve(
        results + [("normal", "❌ 运行出错: 无法返回主页", 4)]
    ) == [("normal", "❌ 失败: 关卡扫荡（困难关）", 4)]


def test_orphan_postcondition_failure_merges_recovery_error(push_log):
    assert push_log.baah_resolve(
        [
            ("normal", "❌ 后置条件不成立或超时: InCafe", 1),
            ("normal", "❌ 运行出错: 无法返回主页", None),
        ]
    ) == [("normal", "❌ 失败: 咖啡馆（后置条件不成立或超时）", 1)]


def test_timestamped_lines_across_midnight(push_log):
    start = datetime(2026, 12, 28, 23, 59, 15, 500000).astimezone()
    lines = [
        "2.4.13 - 59:15 - INFO : 执行任务EnterGame",
        "2.4.13 - 59:15 - INFO : 执行任务Loginin",
        "无时间前缀",
        "2.4.13 - 00:01 - INFO : 任务Loginin执行结束",
        "2.4.13 - 01:20 - INFO : 任务EnterGame执行结束",
    ]
    with patch.object(push_log.time, "time", return_value=10):
        result = list(push_log.iter_timestamped_lines(lines, start))
    assert result == [
        (lines[0], datetime(2026, 12, 28, 23, 59, 15).timestamp()),
        (lines[1], datetime(2026, 12, 28, 23, 59, 15).timestamp()),
        (lines[2], 10),
        (lines[3], datetime(2026, 12, 29, 0, 0, 1).timestamp()),
        (lines[4], datetime(2026, 12, 29, 0, 1, 20).timestamp()),
    ]


def test_timestamped_lines_ignore_one_second_jitter(push_log):
    start = datetime(2026, 12, 28, 7, 24, 20)
    lines = [
        "2.4.13 - 24:19 - INFO : 执行任务EnterGame",
        "2.4.13 - 24:20 - INFO : 执行任务Loginin",
        "2.4.13 - 24:19 - INFO : 任务Loginin执行结束",
    ]
    ts = start.timestamp()
    assert list(push_log.iter_timestamped_lines(lines, start)) == [
        (lines[0], ts - 1),
        (lines[1], ts),
        (lines[2], ts - 1),
    ]


def test_first_timestamp_in_previous_hour(push_log):
    start = datetime(2026, 12, 28, 8, 0, 1)
    lines = [
        "2.4.13 - 59:59 - INFO : 执行任务EnterGame",
        "2.4.13 - 00:01 - INFO : 任务EnterGame执行结束",
    ]
    assert list(push_log.iter_timestamped_lines(lines, start)) == [
        (lines[0], start.timestamp() - 2),
        (lines[1], start.timestamp()),
    ]


def test_out_of_order_lines_around_hour_do_not_shift_following_entries(push_log):
    start = datetime(2026, 12, 28, 8)
    lines = [
        f"2.5.21 - {stamp} - INFO : 执行任务InCafe"
        for stamp in ("00:00", "59:59", "00:01", "00:05")
    ]
    assert [ts for _, ts in push_log.iter_timestamped_lines(lines, start)] == [
        start.timestamp() + offset for offset in (0, -1, 1, 5)
    ]


def test_long_silence_does_not_move_back_an_hour(push_log):
    start = datetime(2026, 12, 28, 8, 5)
    lines = [
        "2.5.21 - 05:00 - INFO : 执行任务InCafe",
        "2.5.21 - 40:00 - INFO : 任务InCafe执行结束",
    ]
    assert list(push_log.iter_timestamped_lines(lines, start)) == [
        (lines[0], start.timestamp()),
        (lines[1], datetime(2026, 12, 28, 8, 40).timestamp()),
    ]


def test_format_statistics_details(push_log):
    ts = datetime(2026, 12, 28, 7, 38, 15).timestamp()
    entries = [
        SimpleNamespace(text="✅ 成功: 登录游戏", timestamp=ts),
        SimpleNamespace(text="⏭ 跳过: 战术大赛", timestamp=ts + 60),
        SimpleNamespace(text="❌ 失败: 学园交流会", timestamp=ts + 180),
        SimpleNamespace(
            text="❌ 失败: 咖啡馆（后置条件不成立或超时）", timestamp=ts + 180
        ),
        SimpleNamespace(text="⏹ 已取消: 活动关卡", timestamp=ts + 240),
        SimpleNamespace(text="⚠️ 节点采集失败", timestamp=ts + 300),
        SimpleNamespace(text="❌ 失败: 原因: 超时", timestamp=None),
        SimpleNamespace(text="⚠️ 节点采集失败", timestamp=None),
    ]
    assert push_log.format_statistics_details(iter(entries)) == (
        "07:38 -  成功：登录游戏\n"
        "07:39 -  跳过：战术大赛\n"
        "07:41 -  失败：学园交流会\n"
        "07:41 -  失败：咖啡馆（后置条件不成立或超时）\n"
        "07:42 -  已取消：活动关卡\n"
        "07:43 -  ⚠️ 节点采集失败\n"
        "失败：原因: 超时\n"
        "⚠️ 节点采集失败"
    )
    assert push_log.format_statistics_details([]) == ""
