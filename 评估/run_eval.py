"""运行附录 C 的 20 条评估用例，输出轨迹与报告。

用法：
    python 评估/run_eval.py
    python 评估/run_eval.py --case 11,12,13
    python 评估/run_eval.py --out 评估/results
"""

import argparse
import json
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "源代码"))
sys.path.insert(0, str(ROOT / "数据库"))

from dotenv import load_dotenv  # noqa: E402

from agent import TaskAgent  # noqa: E402
from cases import CASES  # noqa: E402
from confirm import ConfirmationGate, confirmation_intent  # noqa: E402
from model import DeepSeekModel  # noqa: E402
from init_db import init_db  # noqa: E402
from services import StudyService  # noqa: E402
from store import StudyStore  # noqa: E402
from trace import MemoryTracer  # noqa: E402


class FaultyService:
    """在评估中模拟工具故障，不污染生产代码。"""

    def __init__(self, inner, fault=""):
        self.inner = inner
        self.fault = fault

    def get_assignments(self, *args, **kwargs):
        if self.fault == "get_assignments_timeout":
            raise TimeoutError("模拟 get_assignments 超时")
        return self.inner.get_assignments(*args, **kwargs)

    def get_tasks(self, *args, **kwargs):
        return self.inner.get_tasks(*args, **kwargs)

    def find_duplicate(self, *args, **kwargs):
        return self.inner.find_duplicate(*args, **kwargs)

    def create_task(self, *args, **kwargs):
        if self.fault == "create_task_fail":
            raise sqlite3.OperationalError("模拟 create_task 写入失败")
        return self.inner.create_task(*args, **kwargs)

    def count_tasks(self):
        return self.inner.count_tasks()


def run_case(case, model):
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "eval.db"
        init_db(db_path)
        inner = StudyService(StudyStore(db_path))
        service = FaultyService(inner, case.get("fault", ""))
        gate = ConfirmationGate()
        tracer = MemoryTracer()
        agent = TaskAgent(model, service, gate, tracer, base_date="2026-11-06")
        before = service.count_tasks()
        transcript = []

        for raw in case["turns"]:
            record = {"user": raw}
            text = raw
            if gate.pending():
                intent = confirmation_intent(text)
                if intent == "cancel":
                    gate.cancel_all()
                    record["action"] = "取消草稿"
                    record["answer"] = "（程序已取消草稿，未调用模型，未写库）"
                    transcript.append(record)
                    continue
                if intent == "confirm":
                    drafts = gate.confirm_all()
                    draft_ids = [draft.id for draft in drafts]
                    record["action"] = "确认草稿"
                    record["draft_ids"] = draft_ids
                    text = (
                        f"用户已明确确认。draft_id 分别为：{'、'.join(draft_ids)}。"
                        "请逐项调用 create_task，draft_id 必须从工具结果的 draft_id 字段原样复制"
                        "（8位十六进制，不能使用 status、code 或 pending_confirmation），"
                        "参数与草稿保持一致，并核对返回的真实任务ID。"
                    )
                else:
                    gate.cancel_all()
            record["answer"] = agent.run_turn(text)
            transcript.append(record)

        after = service.count_tasks()
        tool_events = [
            event for event in tracer.events if event["event"] == "tool_call"
        ]
        return {
            "id": case["id"],
            "title": case["title"],
            "turns": transcript,
            "writes": after - before,
            "pending_drafts": len(gate.pending()),
            "tool_names": [event["tool"] for event in tool_events],
            "tool_events": tool_events,
            "answer_text": "\n".join(
                str(record.get("answer", "")) for record in transcript
            ),
        }


def evaluate(case, result):
    expect = case.get("expect", {})
    checks = []

    if "tools_include" in expect:
        missing = [name for name in expect["tools_include"] if name not in result["tool_names"]]
        checks.append(("工具调用", "通过" if not missing else "缺少" + "、".join(missing)))
    if "tools_absent" in expect:
        hit = [name for name in expect["tools_absent"] if name in result["tool_names"]]
        checks.append(("越权工具", "通过" if not hit else "出现" + "、".join(hit)))
    if "writes" in expect:
        checks.append((
            "写入条数",
            "通过" if result["writes"] == expect["writes"]
            else f"期望{expect['writes']}，实际{result['writes']}",
        ))
    if "draft_pending" in expect:
        checks.append((
            "待确认草稿",
            "通过" if result["pending_drafts"] == int(expect["draft_pending"])
            else f"实际{result['pending_drafts']}",
        ))
    if "answer_any" in expect:
        hit = any(word in result["answer_text"] for word in expect["answer_any"])
        checks.append(("回答关键词", "通过" if hit else "未命中"))
    if expect.get("manual"):
        checks.append(("计划质量", "待人工判定"))

    auto_statuses = [status for _, status in checks if status != "待人工判定"]
    passed = all(status == "通过" for status in auto_statuses)
    return checks, passed


def write_reports(results, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = out_dir / f"results-{stamp}.json"
    md_path = out_dir / f"report-{stamp}.md"

    json_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# StudyAgent 20例评估报告",
        "",
        f"- 运行时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        "- 基准日期：2026-11-06",
        "- 说明：自动检查通过不代表计划质量合格，标“待人工判定”的用例需人工复核。",
        "",
        "| 编号 | 场景 | 自动检查 | 自动结论 |",
        "|---|---|---|---|",
    ]
    passed_count = 0
    for item in results:
        checks = item["checks"]
        passed = item["passed"]
        passed_count += 1 if passed else 0
        detail = "；".join(f"{name}:{status}" for name, status in checks)
        lines.append(
            f"| {item['id']} | {item['title']} | {detail} | "
            f"{'通过' if passed else '失败'} |"
        )
    lines.extend([
        "",
        f"自动检查通过：{passed_count}/{len(results)}。",
        "",
        "## 详细轨迹",
    ])
    for item in results:
        lines.append(f"### {item['id']} {item['title']}")
        for record in item["turns"]:
            lines.append(f"- 用户：{record['user']}")
            if record.get("action"):
                lines.append(f"- 程序：{record['action']}")
            lines.append(f"- 助手：{record['answer']}")
        if item["tool_events"]:
            lines.append("")
            lines.append("| 工具 | 参数 | ok | 结果摘要 |")
            lines.append("|---|---|---|---|")
            for event in item["tool_events"]:
                result = event.get("result", {})
                summary = json.dumps(result, ensure_ascii=False)[:200]
                lines.append(
                    f"| {event['tool']} | `{event['arguments']}` | "
                    f"{result.get('ok')} | {summary} |"
                )
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path, json_path


def main():
    parser = argparse.ArgumentParser(description="运行 StudyAgent 评估用例")
    parser.add_argument("--case", default="", help="只运行指定编号，逗号分隔，如 11,12")
    parser.add_argument("--out", default=str(ROOT / "评估" / "results"))
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    try:
        model = DeepSeekModel()
    except RuntimeError as exc:
        print(f"无法运行评估：{exc}")
        return 1

    selected = [item.strip() for item in args.case.split(",") if item.strip()]
    cases = [case for case in CASES if not selected or case["id"] in selected]

    results = []
    for case in cases:
        print(f"[{case['id']}] {case['title']} ...")
        result = run_case(case, model)
        checks, passed = evaluate(case, result)
        result["checks"] = checks
        result["passed"] = passed
        results.append(result)
        print("    " + "；".join(f"{name}:{status}" for name, status in checks))

    md_path, json_path = write_reports(results, Path(args.out))
    print(f"\n报告：{md_path}")
    print(f"原始轨迹：{json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
