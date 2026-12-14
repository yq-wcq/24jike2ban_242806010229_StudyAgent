import json

from agent import TaskAgent
from model import ScriptedModel
from trace import MemoryTracer


def tool_reply(name, arguments, call_id="call_1"):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }],
    }


def test_agent_uses_real_tool_result(store, service, gate):
    store.seed_assignments([
        ("数据结构", "链表实验报告", "2026-11-09", "pending", "实现单链表"),
    ])
    model = ScriptedModel([
        tool_reply("get_assignments", {"course": "数据结构"}),
        {"role": "assistant", "content": "数据结构有一项作业：链表实验报告，11月9日截止。"},
    ])
    agent = TaskAgent(model, service, gate, MemoryTracer(), base_date="2026-11-06")

    answer = agent.run_turn("查一下数据结构的作业")

    assert "链表实验报告" in answer
    tool_messages = [m for m in agent.messages if m["role"] == "tool"]
    assert len(tool_messages) == 1
    assert tool_messages[0]["tool_call_id"] == "call_1"
    assert json.loads(tool_messages[0]["content"])["ok"] is True


def test_tool_error_is_returned_to_model(store, service, gate):
    model = ScriptedModel([
        tool_reply("get_assignments", {"due_before": "2026-13-01"}),
        {"role": "assistant", "content": "查询失败：日期格式不合法，请确认日期。"},
    ])
    agent = TaskAgent(model, service, gate, MemoryTracer(), base_date="2026-11-06")

    answer = agent.run_turn("查一下下周的作业")

    tool_message = [m for m in agent.messages if m["role"] == "tool"][0]
    result = json.loads(tool_message["content"])
    assert result["ok"] is False
    assert "失败" in answer


def test_step_limit_stops_loop(store, service, gate):
    model = ScriptedModel([
        tool_reply("get_tasks", {}, "call_1"),
        tool_reply("get_tasks", {}, "call_2"),
    ])
    agent = TaskAgent(model, service, gate, MemoryTracer(), base_date="2026-11-06", max_steps=2)

    answer = agent.run_turn("一直查")

    assert "步数上限" in answer


def test_reset_clears_messages_and_drafts(store, service, gate):
    model = ScriptedModel([tool_reply("get_tasks", {})])
    agent = TaskAgent(model, service, gate, MemoryTracer(), base_date="2026-11-06")
    agent.run_turn("查任务")
    gate.propose({"title": "x"})
    agent.reset()
    assert agent.messages == []
    assert gate.pending() == []
