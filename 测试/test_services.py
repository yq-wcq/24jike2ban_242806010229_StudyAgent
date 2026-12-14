import pytest

from services import DomainError, StudyService


def test_create_and_query(store):
    service = StudyService(store)
    task = service.create_task("复习链表", "数据结构", "2026-11-08", "high")
    assert task["id"] == 1
    assert task["status"] == "pending"
    assert service.get_tasks(course="数据结构")[0]["title"] == "复习链表"


def test_duplicate_is_rejected(store):
    service = StudyService(store)
    service.create_task("复习链表", "数据结构", "2026-11-08", "high")
    with pytest.raises(DomainError) as error:
        service.create_task("复习链表", "数据结构", "2026-11-08", "low")
    assert error.value.code == "duplicate"


def test_completed_duplicate_is_allowed(store):
    service = StudyService(store)
    first = service.create_task("复习链表", "数据结构", "2026-11-08", "high")
    with store.connect() as conn:
        with conn:
            conn.execute("UPDATE tasks SET status = 'done' WHERE id = ?", (first["id"],))
    second = service.create_task("复习链表", "数据结构", "2026-11-08", "high")
    assert second["id"] != first["id"]


def test_invalid_priority(store):
    service = StudyService(store)
    with pytest.raises(DomainError) as error:
        service.create_task("任务", "课程", "2026-11-08", "urgent")
    assert error.value.code == "invalid_priority"


def test_assignment_date_boundary(store):
    store.seed_assignments([
        ("数据结构", "链表实验报告", "2026-11-09", "pending", ""),
        ("数据库原理", "SQL综合练习", "2026-11-11", "pending", ""),
    ])
    service = StudyService(store)
    result = service.get_assignments(due_before="2026-11-09")
    assert len(result) == 1
