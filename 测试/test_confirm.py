import pytest

from confirm import ConfirmationGate, DraftError, confirmation_intent


def test_confirm_is_required_before_execution():
    gate = ConfirmationGate()
    draft = gate.propose({"title": "x"})
    with pytest.raises(DraftError):
        gate.require_confirmed(draft.id)
    gate.confirm_all()
    assert gate.require_confirmed(draft.id).id == draft.id


def test_consumed_draft_cannot_repeat():
    gate = ConfirmationGate()
    draft = gate.propose({"title": "x"})
    gate.confirm_all()
    gate.mark_consumed(draft.id)
    with pytest.raises(DraftError):
        gate.require_confirmed(draft.id)


def test_cancel_clears_drafts():
    gate = ConfirmationGate()
    gate.propose({"title": "x"})
    assert gate.cancel_all() == 1
    assert gate.pending() == []


def test_confirmation_intent():
    assert confirmation_intent("确认创建刚才的待办") == "confirm"
    assert confirmation_intent("好的") == "confirm"
    assert confirmation_intent("拒绝创建刚才的待办") == "cancel"
    assert confirmation_intent("取消") == "cancel"
    assert confirmation_intent("为软件工程作业创建待办") == ""


def test_new_request_does_not_count_as_confirmation():
    assert confirmation_intent("帮我创建另一个高优先级任务") == ""
