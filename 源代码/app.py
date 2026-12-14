"""应用层：加载配置、装配对象、提供 CLI 交互。"""

import logging
import os
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

from agent import TaskAgent
from confirm import ConfirmationGate, confirmation_intent
from model import DeepSeekModel
from services import StudyService
from store import StudyStore
from trace import JsonlTracer

ROOT = Path(__file__).resolve().parent.parent


def main():
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    base_date = os.getenv("BASE_DATE", "").strip() or date.today().isoformat()
    try:
        model = DeepSeekModel()
    except RuntimeError as exc:
        print(f"无法启动：{exc}")
        return

    store = StudyStore(ROOT / "data" / "study.db")
    service = StudyService(store)
    gate = ConfirmationGate()
    tracer = JsonlTracer(
        ROOT / "logs" / f"session-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    )
    agent = TaskAgent(model, service, gate, tracer, base_date=base_date)

    print("StudyAgent 已启动。")
    print(f"基准日期：{base_date}；数据文件：data/study.db；轨迹：{tracer.path}")
    print("命令：/exit 退出，/reset 清空会话（保留任务）。")
    print("说明：创建待办需要你明确输入“确认”，程序才会写库。")

    while True:
        try:
            text = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            break
        if text == "/exit":
            break
        if text == "/reset":
            agent.reset()
            print("会话已清空，任务数据保留。")
            continue
        if not text:
            continue

        intent = confirmation_intent(text) if gate.pending() else ""
        if intent == "cancel":
            gate.cancel_all()
            tracer.event("user_cancel")
            print("助手：已取消待创建的草稿，数据库未发生变化。")
            continue
        if intent == "confirm":
            drafts = gate.confirm_all()
            draft_ids = [draft.id for draft in drafts]
            tracer.event("user_confirm", draft_ids=draft_ids)
            print(f"助手：已确认 {len(draft_ids)} 项草稿，正在写入...")
            text = (
                f"用户已明确确认。draft_id 分别为：{'、'.join(draft_ids)}。"
                "请逐项调用 create_task，draft_id 必须从工具结果的 draft_id 字段原样复制"
                "（8位十六进制，不能使用 status、code 或 pending_confirmation），"
                "参数与草稿保持一致，并核对每个返回的真实任务ID；失败项要如实说明。"
            )
        elif gate.pending():
            gate.cancel_all()
            print("助手：之前的创建草稿已失效，如需创建请重新提出。")

        try:
            print("助手：" + agent.run_turn(text))
        except Exception:
            logging.exception("模型请求失败")
            print("助手：请求失败。已有操作可能已执行，请先查询任务，勿直接重复新增。")
            agent.reset()
            continue

        if gate.pending():
            print("（检测到待确认草稿：输入“确认”写入，或“取消”放弃。）")


if __name__ == "__main__":
    main()
