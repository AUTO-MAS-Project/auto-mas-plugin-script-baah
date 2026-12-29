"""收尾回读只交付真实胜出的具名规则，不从通知正文反推原因。"""

import asyncio
import threading
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, Mock

import pytest
from auto_mas_core.host.core import Notify
from auto_mas_core.host.models_task import (
    LogRecord,
    TaskItem,
    TaskScriptItem,
    TaskUserItem,
)
from auto_mas_core.host.task_run_flow import observe_run
from auto_mas_core.host.utils import log_box

from baah_adapter import auto_proxy
from baah_adapter.config import BAAHConfig, BAAHUserConfig
from baah_adapter.expander import BAAHExpander
from baah_adapter.tools import push_log


@pytest.fixture
def pipeline():
    pipeline = log_box.LogPipeline()
    for rule in push_log.BAAH_PUSH_RULES:
        pipeline.add_rule(*rule)
    pipeline.postprocessors.append(push_log.baah_resolve)
    return pipeline


@pytest.mark.parametrize("marker", ["运行任务", "start running tasks"])
def test_round_start_requires_exact_native_info_line(pipeline, marker):
    pipeline.feed("2.5.21 - 03:00 - INFO : 执行任务EnterGame")
    for line in [
        f"INFO : {marker}",
        f"2.5.21 - 03:00 - WARN : {marker}",
        f"2.5.21 - 03:00 - INFO : Previous {marker}",
        f"2.5.21 - 03:00 - INFO : {marker} ...",
    ]:
        pipeline.feed(line)
    pipeline.feed("2.5.21 - 03:01 - INFO : 执行任务Loginin")
    pipeline.feed("2.5.21 - 03:02 - INFO : 任务Loginin执行结束")
    pipeline.feed("2.5.21 - 03:03 - INFO : 任务EnterGame执行结束")
    assert [entry.text for entry in pipeline.finish()] == ["✅ 成功: 登录游戏"]


@pytest.mark.parametrize(
    "lines",
    [
        [
            "INFO : 执行任务InCafe",
            "WARN : 任务InCafe执行后条件不成立或超时",
            "WARN : 任务InContest执行前条件不成立或超时，跳过此任务",
            "INFO : 执行任务InShop",
            "INFO : 任务InShop执行后条件不成立或超时",
            "INFO : 执行任务NormalItems",
            "WARN : 任务NormalItems执行后条件不成立或超时",
            "INFO : 任务InShop执行结束",
        ],
        [
            "INFO : Run task InCafe",
            "WARN : The condition after the task InCafe is not met or timed out",
            "WARN : The condition before the task InContest is not met or timed out, skip this task",
            "INFO : Run task InShop",
            "INFO : The condition after the task InShop is not met or timed out",
            "INFO : Run task NormalItems",
            "WARN : The condition after the task NormalItems is not met or timed out",
            "INFO : Task InShop execution completed",
        ],
    ],
    ids=["zh", "en"],
)
def test_postcondition_recovery_allows_following_tasks(pipeline, lines):
    for ts, line in enumerate(lines):
        pipeline.feed(f"2.5.21 - 41:00 - {line}", timestamp=ts)
    assert [(entry.text, entry.timestamp) for entry in pipeline.finish()] == [
        ("❌ 失败: 咖啡馆（后置条件不成立或超时）", 1),
        ("⏭ 跳过: 战术大赛", 2),
        ("✅ 成功: 商店", 7),
    ]
    assert pipeline.matched_keys == ["baah.task_not_ready"]


@pytest.mark.parametrize(
    ("start", "warning", "error"),
    [
        ("执行任务InCafe", "任务InCafe执行后条件不成立或超时", "运行出错"),
        (
            "Run task InCafe",
            "The condition after the task InCafe is not met or timed out",
            "Error occurred",
        ),
    ],
)
def test_postcondition_recovery_failure_is_reported_once(
    pipeline, start, warning, error
):
    pipeline.feed(f"2.5.21 - 41:00 - INFO : {start}", timestamp=1)
    pipeline.feed(f"2.5.21 - 41:01 - WARN : {warning}", timestamp=2)
    pipeline.feed(
        f"2.5.21 - 41:02 - ERROR : {error}: 任务InCafe执行后条件不成立或超时，且无法正确返回主页，程序退出",
        timestamp=3,
    )
    assert [(entry.text, entry.timestamp) for entry in pipeline.finish()] == [
        ("❌ 失败: 咖啡馆（后置条件不成立或超时）", 3)
    ]


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (
            "New version detected, auto update is not enabled, please update manually",
            "检测到新版本，未开启游戏包体更新，请手动更新",
        ),
        ("temporary failure token=secret", "BAAH 运行出错（详见运行日志）"),
        ("运行出错: token=secret", "BAAH 运行出错（详见运行日志）"),
    ],
)
def test_english_error_only_exposes_manual_update(pipeline, reason, expected):
    pipeline.feed(f"2.5.21 - 41:00 - ERROR : Error occurred: {reason}")
    assert [entry.text for entry in pipeline.finish()] == [f"❌ 失败: {expected}"]


def test_english_rules_ignore_quoted_or_incomplete_lines(pipeline):
    for line in [
        "INFO : Run task InCafe",
        "2.5.21 - 41:00 - INFO : Error occurred: temporary failure",
        "2.5.21 - 41:01 - INFO : Run task InShop later",
        "2.5.21 - 41:02 - WARN : Task InCafe execution completed",
        "2.5.21 - 41:03 - INFO : The condition before the task InCafe is not met or timed out, skip this task",
        "2.5.21 - 41:04 - WARN : The condition after the task InCafe is not met or timed out, retry",
        "2.5.21 - 41:05 - WARN : 任务InCafe执行后条件不成立或超时，重试",
    ]:
        pipeline.feed(line)
    assert pipeline.finish() == []
    assert pipeline.matched_keys == []


async def _build_proxy(tmp_path):
    root = TaskItem()
    await root.activate()
    sid = root.scripts.add(
        TaskScriptItem,
        payload={"info": {"script_id": str(uuid.uuid4()), "name": "BAAH"}},
    )
    await root.scripts.commit()
    script = root.scripts[sid]
    uid = script.users.add(
        TaskUserItem, payload={"info": {"user_id": str(uuid.uuid4()), "name": "User"}}
    )
    await script.users.commit()
    user = script.users[uid]

    exe = tmp_path / "BAAH.exe"
    exe.touch()
    config, account = BAAHConfig(script={"baah_path": exe}), BAAHUserConfig()
    await config.activate()
    await account.activate()
    expander = BAAHExpander(script, config)
    proxy = expander.build_worker(user, account)
    return root, script, user, expander, proxy


@pytest.mark.asyncio
async def test_report_delivers_only_named_source_matches_once(tmp_path, monkeypatch):
    _, script, user, expander, proxy = await _build_proxy(tmp_path)
    lines = (
        "运行出错: 任务InCafe执行前条件不成立或超时\n任务Test执行前条件不成立或超时\n"
    )
    key, node = "baah.task_not_ready", "⏭ 跳过: Test"
    path = tmp_path / "current.log"
    path.touch()
    proxy._prepare_log_details(path, enabled=True, rotated_name=None)
    path.write_text(lines, encoding="utf-8")

    seen = []
    with observe_run(
        lambda owner, p: seen.append(
            (owner, p.stage, p.state, p.key, threading.get_ident())
        )
    ):
        await asyncio.gather(proxy._close_log_details(), proxy._close_log_details())
    assert seen == [(proxy, "special", "matched", key, threading.get_ident())]
    assert node in [entry.text for entry in proxy.push_log]

    expander._installation_ready = True
    expander.begin_time = "2026-11-01 12:00:00"
    published = AsyncMock()
    monkeypatch.setattr(Notify, "push_proxy_result", published)
    await user.set_state(status="异常")
    await expander.finish()
    report = published.await_args.kwargs["report"]
    assert report.completed_count == 0 and report.uncompleted_count == 1
    assert node in report.result and node in script.log


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stopped", "attempt_status", "tail", "expected"),
    [
        (True, "BAAH 正常运行中", "", "⏹ 已取消"),
        (True, "未开始监看日志", "", "⏹ 已取消"),
        (True, "BAAH 正常运行中", "运行出错: actual fault\n", "❌ 失败"),
        (True, "BAAH 运行出错", "", "❌ 失败"),
        (False, "脚本进程超时", "", "❌ 失败"),
    ],
)
async def test_log_close_resolves_inflight_node_by_actual_stop(
    tmp_path, stopped, attempt_status, tail, expected
):
    root, _, user, _, proxy = await _build_proxy(tmp_path)
    proxy.cur_user_log = await user.add_log_record(
        datetime.now().astimezone(), LogRecord()
    )
    await proxy.cur_user_log.set_state(status=attempt_status)
    path = tmp_path / "current.log"
    path.touch()
    proxy._prepare_log_details(path, enabled=True, rotated_name=None)
    path.write_text(
        "执行任务EnterGame\n任务EnterGame执行结束\n"
        "任务NoWork执行前条件不成立或超时\n执行任务InContest\n" + tail,
        encoding="utf-8",
    )

    # 模拟宿主先标记取消，再级联到 worker 关闭节点日志的时序。
    await root.set_state(status="cancelled" if stopped else "running")
    await asyncio.gather(proxy._close_log_collect(), proxy._close_log_collect())
    assert [entry.text for entry in proxy.push_log] == [
        "✅ 成功: 登录游戏",
        "⏭ 跳过: NoWork",
        f"{expected}: 战术大赛",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("with_details", [False, True])
async def test_statistics_report_details(tmp_path, monkeypatch, with_details):
    _, _, _, _, proxy = await _build_proxy(tmp_path)
    proxy.run_complete = True
    if with_details:
        path = tmp_path / "current.log"
        path.touch()
        proxy._prepare_log_details(path, enabled=True, rotated_name=None)
        proxy._log_collect_start_time = datetime(2026, 12, 28, 7, 59, 15).astimezone()
        path.write_text(
            "2.4.13 - 59:20 - INFO : 任务EnterGame执行结束\n"
            "2.4.13 - 00:12 - INFO : 任务InCafe执行结束\n",
            encoding="utf-8",
        )
        await proxy._close_log_details()

    build = Mock(wraps=auto_proxy.build_script_statistics_payload)
    published = AsyncMock()
    monkeypatch.setattr(auto_proxy, "build_script_statistics_payload", build)
    monkeypatch.setattr(Notify, "push_statistics_report", published)
    await proxy._push_statistic(manual_update=False)

    published.assert_awaited_once()
    kwargs = build.call_args.kwargs
    assert kwargs["result_label"] == "BAAH 执行结果"
    assert "result_block_body" not in kwargs["message"]
    assert "text_result" not in kwargs
    expected = "代理任务全部完成"
    if with_details:
        expected += "\n07:59 -  成功：登录游戏\n08:00 -  成功：咖啡馆"
    assert kwargs["message"]["user_result"] == expected
    payload = published.await_args.kwargs["payload"]
    assert payload.text.endswith(f"BAAH 执行结果: {expected}\n\n")
    html = payload.html.resolve()
    assert expected in html
    assert "一条龙分步结果" not in html
