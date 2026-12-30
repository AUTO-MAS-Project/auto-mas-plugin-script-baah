"""Task report nodes use the actual Chinese/English BAAH 2.5.21 logger contract.

Task.py:63/67/73 and BAAH.py:701/825, upstream 46f9172ebd5dfa0824ebae9b7243064b8da295e5.
"""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from auto_mas_core.host.core import Notify
from auto_mas_core.host.models_task import (
    LogRecord,
    TaskItem,
    TaskScriptItem,
    TaskUserItem,
)
from auto_mas_core.host.task_run_flow import observe_run

from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander

SECRET = "fixture-only-token=never-forward"
MANUAL = "New version detected, auto update is not enabled, please update manually"
MANUAL_ZH = "检测到新版本，未开启游戏包体更新，请手动更新"


def native_line(language, action, node=""):
    templates = {
        "zh": {
            "round": ("INFO", "运行任务"),
            "start": ("INFO", f"执行任务{node}"),
            "success": ("INFO", f"任务{node}执行结束"),
            "skip": ("WARN", f"任务{node}执行前条件不成立或超时，跳过此任务"),
            "error": ("ERROR", f"运行出错: {node}"),
        },
        "en": {
            "round": ("INFO", "start running tasks"),
            "start": ("INFO", f"Run task {node}"),
            "success": ("INFO", f"Task {node} execution completed"),
            "skip": (
                "WARN",
                f"The condition before the task {node} is not met or timed out, skip this task",
            ),
            "error": ("ERROR", f"Error occurred: {node}"),
        },
    }
    level, message = templates[language][action]
    return f"2.5.21 - 03:00 - {level} : {message}\n"


async def build_worker(tmp_path):
    root = TaskItem()
    await root.activate()
    script_id = root.scripts.add(
        TaskScriptItem, payload={"info": {"script_id": str(uuid4()), "name": "BAAH"}}
    )
    await root.scripts.commit()
    script = root.scripts[script_id]
    user_id = script.users.add(
        TaskUserItem, payload={"info": {"user_id": str(uuid4()), "name": "Fixture"}}
    )
    await script.users.commit()
    user = script.users[user_id]
    exe = tmp_path / "BAAH.exe"
    exe.touch()
    config = BAAHConfig(script={"baah_path": exe})
    account = BAAHUserConfig()
    await config.activate()
    await account.activate()
    expander = BAAHExpander(script, config)
    proxy = expander.build_worker(user, account)
    proxy.cur_user_log = await user.add_log_record(
        datetime.now().astimezone(), LogRecord()
    )
    return root, expander, proxy


async def collect_report(tmp_path, monkeypatch, lines, *, cancelled, attempt_status):
    root, expander, proxy = await build_worker(tmp_path)
    path = tmp_path / "current.log"
    path.touch()
    proxy._prepare_log_details(path, enabled=True, rotated_name=None)
    path.write_text("".join(lines), encoding="utf-8")
    # Actual raw account log and host result remain available independently of notification extraction.
    await proxy.cur_user_log.set_state(status=attempt_status, content=lines)
    await proxy.user_info.set_state(
        status="完成" if attempt_status == "Success!" else "异常"
    )
    if cancelled:
        await root.set_state(status="cancelled")
    seen = []
    with observe_run(
        lambda owner, p: seen.append((owner, p.key)) if p.stage == "special" else None
    ):
        await asyncio.gather(proxy._close_log_collect(), proxy._close_log_collect())
    expander._installation_ready = True
    expander.begin_time = "2026-12-26 12:00:00"
    published = AsyncMock()
    monkeypatch.setattr(Notify, "push_proxy_result", published)
    await expander.finish()
    published.assert_awaited_once()
    report = published.await_args.kwargs["report"]
    details = [entry.text for entry in proxy.push_log]
    assert path.read_text(encoding="utf-8") == "".join(lines)
    assert list(proxy.cur_user_log.content) == lines
    assert SECRET not in report.result
    return details, report, seen, proxy


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize(
    "outcome", ["completed", "failed", "cancelled", "cancelled_after_error"]
)
async def test_actual_bilingual_task_report(tmp_path, monkeypatch, language, outcome):
    lines = [
        native_line(language, "start", "EnterGame"),
        native_line(language, "success", "EnterGame"),
        native_line(language, "skip", "CollectMails"),
        native_line(language, "start", "InCafe"),
        native_line(language, "success", "InCafe"),
        native_line(language, "start", "InCafe"),
        native_line(language, "success", "InCafe"),
    ]
    if language == "en":
        # Normal diagnostic text may mention these messages; only native matching event lines count.
        lines += [
            "2.5.21 - 03:00 - INFO : Previous Run task FakeStart\n",
            "2.5.21 - 03:00 - INFO : Debug Task FakeFinish execution completed\n",
            "2.5.21 - 03:00 - INFO : The condition before the task FakeSkip is not met or timed out, skip this task\n",
            "2.5.21 - 03:00 - INFO : Error occurred: " + SECRET + "\n",
        ]
    expected = ["✅ 成功: 登录游戏", "⏭ 跳过: 邮件", "✅ 成功: 咖啡馆"]
    stopped = outcome in {"cancelled", "cancelled_after_error"}
    if outcome == "completed":
        status = "Success!"
    else:
        lines += [
            native_line(language, "start", "InContest"),
            native_line(language, "start", "ScrollSelect"),
        ]
        if outcome != "cancelled":
            # Error body deliberately looks like another completion. Only the real exception wins.
            reason = (
                "Task FalseSuccess execution completed "
                if language == "en"
                else "任务FalseSuccess执行结束 "
            ) + SECRET
            lines.append(native_line(language, "error", reason))
        status = "BAAH 正常运行中" if stopped else "BAAH 运行出错"
        terminal = "⏹ 已取消" if outcome == "cancelled" else "❌ 失败"
        expected.append(f"{terminal}: 战术大赛")
    details, report, seen, proxy = await collect_report(
        tmp_path, monkeypatch, lines, cancelled=stopped, attempt_status=status
    )
    assert details == expected
    assert "✅ 成功: 登录游戏, 咖啡馆" in report.result
    assert "⏭ 跳过: 邮件" in report.result
    if outcome != "completed":
        assert f"{terminal}: 战术大赛" in report.result
        assert (
            "列表滚动选择" not in report.result and "ScrollSelect" not in report.result
        )
    assert seen == [(proxy, "baah.task_not_ready")]
    assert report.completed_count == int(outcome == "completed")
    assert report.uncompleted_count == int(outcome != "completed")
    assert "FalseSuccess" not in report.result
    assert "FakeStart" not in report.result and "FakeSkip" not in report.result


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["zh", "en"])
async def test_restart_discards_unfinished_tasks(tmp_path, monkeypatch, language):
    lines = [
        native_line(language, "round"),
        native_line(language, "start", "EnterGame"),
        native_line(language, "start", "Loginin"),
        native_line(language, "round"),
        native_line(language, "start", "EnterGame"),
        native_line(language, "success", "EnterGame"),
        native_line(language, "start", "InCafe"),
        native_line(language, "success", "InCafe"),
        native_line(language, "skip", "InContest"),
    ]
    details, report, seen, proxy = await collect_report(
        tmp_path, monkeypatch, lines, cancelled=False, attempt_status="Success!"
    )
    assert details == ["✅ 成功: 登录游戏", "✅ 成功: 咖啡馆", "⏭ 跳过: 战术大赛"]
    assert "❌ 失败" not in report.result
    assert seen == [(proxy, "baah.task_not_ready")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reason, expected",
    [
        (MANUAL, f"❌ 失败: {MANUAL_ZH}"),
        (f"Connection refused: {SECRET}", "❌ 失败: BAAH 运行出错（详见运行日志）"),
    ],
)
async def test_english_top_level_failure_before_task(
    tmp_path, monkeypatch, reason, expected
):
    lines = [native_line("en", "error", reason)]
    details, report, seen, _ = await collect_report(
        tmp_path, monkeypatch, lines, cancelled=False, attempt_status="BAAH 运行出错"
    )
    assert details == [expected]
    assert expected in report.result
    assert seen == []


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize(
    ("scenario", "cancelled", "completed", "expected"),
    [
        (
            "next_cancelled",
            True,
            False,
            [
                "❌ 失败: 咖啡馆（后置条件不成立或超时）",
                "⏹ 已取消: 邮件",
            ],
        ),
        (
            "next_completed",
            False,
            True,
            [
                "❌ 失败: 咖啡馆（后置条件不成立或超时）",
                "✅ 成功: 邮件",
            ],
        ),
        (
            "last_completed",
            False,
            True,
            ["❌ 失败: 咖啡馆（后置条件不成立或超时）"],
        ),
        (
            "recovery_failed",
            False,
            False,
            ["❌ 失败: 咖啡馆（后置条件不成立或超时）"],
        ),
        (
            "recovery_cancelled",
            True,
            False,
            ["❌ 失败: 咖啡馆（后置条件不成立或超时）"],
        ),
        (
            "nested_completed",
            False,
            True,
            ["✅ 成功: 登录游戏"],
        ),
        (
            "nested_recovery_failed",
            False,
            False,
            ["❌ 失败: 登录游戏"],
        ),
        (
            "same_task_repeated",
            False,
            True,
            ["❌ 失败: 咖啡馆（后置条件不成立或超时）"],
        ),
        ("info_only", True, False, ["⏹ 已取消: 咖啡馆"]),
    ],
)
async def test_bilingual_postcondition_warning(
    tmp_path, monkeypatch, language, scenario, cancelled, completed, expected
):
    # Fixed upstream 46f9172 Task.run: warning precedes an attempt to return
    # home. A successful recovery returns without a completion marker. An
    # unsuccessful recovery raises a Chinese exception even in English logs.
    lines = []
    recovery_error = "任务InCafe执行后条件不成立或超时，且无法正确返回主页，程序退出"
    post_warning = (
        "任务InCafe执行后条件不成立或超时"
        if language == "zh"
        else "The condition after the task InCafe is not met or timed out"
    )
    home_attempt = "尝试返回主页" if language == "zh" else "Try back to homepage"
    home_success = (
        "返回主页成功" if language == "zh" else "Successfully returned to the home page"
    )
    home_failure = (
        "返回主页失败" if language == "zh" else "Failed to return to home page"
    )
    if scenario.startswith("nested"):
        lines.append(native_line(language, "start", "EnterGame"))
    lines.append(native_line(language, "start", "InCafe"))
    if scenario == "info_only":
        lines.append(f"2.5.21 - 03:00 - INFO : {post_warning}\n")
    else:
        lines += [
            f"2.5.21 - 03:00 - WARN : {post_warning}\n",
            f"2.5.21 - 03:00 - INFO : {home_attempt}\n",
        ]
        if "recovery_failed" in scenario:
            lines += [
                f"2.5.21 - 03:00 - ERROR : {home_failure}\n",
                native_line(language, "error", recovery_error),
            ]
        elif scenario != "recovery_cancelled":
            lines.append(f"2.5.21 - 03:00 - INFO : {home_success}\n")
            if scenario.startswith("next"):
                lines.append(native_line(language, "start", "CollectMails"))
                # INFO lookalikes must not prematurely end B.
                lines.append(
                    f"2.5.21 - 03:00 - INFO : {post_warning.replace('InCafe', 'CollectMails')}\n"
                )
                if scenario == "next_completed":
                    lines.append(native_line(language, "success", "CollectMails"))
            elif scenario == "nested_completed":
                lines.append(native_line(language, "success", "EnterGame"))
            elif scenario == "same_task_repeated":
                lines += [
                    native_line(language, "start", "InCafe"),
                    native_line(language, "success", "InCafe"),
                ]
    if completed:
        lines.append(
            "2.5.21 - 03:00 - INFO : 所有任务结束\n"
            if language == "zh"
            else "2.5.21 - 03:00 - INFO : All tasks are finished\n"
        )
    details, report, seen, _ = await collect_report(
        tmp_path,
        monkeypatch,
        lines,
        cancelled=cancelled,
        attempt_status=(
            "Success!"
            if completed
            else "BAAH 正常运行中"
            if cancelled
            else "BAAH 运行出错"
        ),
    )
    assert details == expected
    for item in expected:
        status, node = item.split(": ", 1)
        assert status in report.result and node in report.result
    assert report.completed_count == int(completed)
    assert report.uncompleted_count == int(not completed)
    assert seen == []
