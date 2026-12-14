import json

import pytest

from tools import execute_tool


def payload(**overrides):
    data = {
        "title": "完成用例建模作业",
        "course": "软件工程",
        "due_at": "2026-11-13",
        "priority": "high",
    }
    data.update(overrides)
    return data


def call(service, gate, name, arguments):
    return execute_tool(service, gate, name, json.dumps(arguments))


def test_create_without_draft_only_proposes(service, gate):
    result = call(service, gate, "create_task", payload())
    assert result["ok"] is False
    assert result["code"] == "confirmation_required"
    assert result["draft_id"]
    assert service.get_tasks() == []
    assert len(gate.pending()) == 1


def test_confirmed_draft_writes_real_task(service, gate):
    first = call(service, gate, "create_task", payload())
    gate.confirm_all()
    second = call(service, gate, "create_task", payload(draft_id=first["draft_id"]))
    assert second["ok"] is True
    assert second["status"] == "created"
    assert second["data"]["id"] == 1
    assert len(service.get_tasks()) == 1


def test_unconfirmed_draft_cannot_write(service, gate):
    first = call(service, gate, "create_task", payload())
    result = call(service, gate, "create_task", payload(draft_id=first["draft_id"]))
    assert result["ok"] is False
    assert result["code"] == "confirmation_required"
    assert service.get_tasks() == []


def test_invalid_draft_id_returns_available_ids(service, gate):
    first = call(service, gate, "create_task", payload())
    result = call(service, gate, "create_task", payload(draft_id="pending_confirmation"))
    assert result["ok"] is False
    assert result["code"] == "confirmation_required"
    assert result["draft_ids"] == [first["draft_id"]]


def test_identical_proposal_reuses_existing_draft(service, gate):
    first = call(service, gate, "create_task", payload())
    second = call(service, gate, "create_task", payload())
    assert second["draft_id"] == first["draft_id"]
    assert len(gate.pending()) == 1


def test_consumed_draft_cannot_be_reused(service, gate):
    first = call(service, gate, "create_task", payload())
    gate.confirm_all()
    assert call(service, gate, "create_task", payload(draft_id=first["draft_id"]))["ok"]
    second = call(service, gate, "create_task", payload(draft_id=first["draft_id"]))
    assert second["ok"] is False
    assert second["code"] == "confirmation_required"
    assert len(service.get_tasks()) == 1


def test_payload_must_match_confirmed_draft(service, gate):
    first = call(service, gate, "create_task", payload())
    gate.confirm_all()
    result = call(service, gate, "create_task", payload(title="另一个标题", draft_id=first["draft_id"]))
    assert result["ok"] is False
    assert result["code"] == "draft_mismatch"
    assert service.get_tasks() == []


def test_duplicate_pending_task_is_blocked(service, gate):
    first = call(service, gate, "create_task", payload())
    gate.confirm_all()
    call(service, gate, "create_task", payload(draft_id=first["draft_id"]))
    duplicate = call(service, gate, "create_task", payload())
    assert duplicate["ok"] is False
    assert duplicate["code"] == "duplicate"
    assert len(service.get_tasks()) == 1


def test_missing_required_title(service, gate):
    result = call(service, gate, "create_task", {"course": "软件工程", "due_at": "2026-11-13"})
    assert result["ok"] is False
    assert result["code"] == "invalid_arguments"


def test_invalid_calendar_date(service, gate):
    result = call(service, gate, "create_task", payload(due_at="2026-02-30"))
    assert result["ok"] is False
    assert result["code"] == "invalid_arguments"
    assert service.get_tasks() == []


def test_extra_argument_rejected(service, gate):
    result = call(service, gate, "create_task", payload(confirmed=True))
    assert result["ok"] is False
    assert result["code"] == "invalid_arguments"


def test_unknown_tool_rejected(service, gate):
    result = execute_tool(service, gate, "delete_task", "{}")
    assert result["ok"] is False
    assert result["code"] == "invalid_arguments"


def test_get_assignments_filters(store, service, gate):
    store.seed_assignments([
        ("数据结构", "链表实验报告", "2026-11-09", "pending", ""),
        ("数据库原理", "SQL综合练习", "2026-11-11", "pending", ""),
        ("操作系统", "进程调度实验", "2026-11-20", "submitted", ""),
    ])
    result = call(service, gate, "get_assignments", {
        "course": "数据结构", "status": "pending"
    })
    assert result["ok"] is True
    assert result["count"] == 1
    assert result["data"][0]["title"] == "链表实验报告"

    result = call(service, gate, "get_assignments", {"due_before": "2026-11-11"})
    assert result["count"] == 2


def test_get_tasks_filters(store, service, gate):
    store.seed_tasks([
        ("复习链表", "数据结构", "2026-11-08", "high", "pending"),
        ("背单词", "英语", "2026-11-10", "normal", "pending"),
        ("数据库实验", "数据库原理", "2026-11-05", "normal", "done"),
    ])
    high = call(service, gate, "get_tasks", {"priority": "high"})
    assert high["count"] == 1
    done = call(service, gate, "get_tasks", {"status": "done"})
    assert done["count"] == 1
