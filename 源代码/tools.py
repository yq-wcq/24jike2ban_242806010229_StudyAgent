"""工具层：定义模型可见的接口，并在本地做二次校验与白名单分发。"""

import json
import logging
import re
import sqlite3
from datetime import date

from confirm import DraftError
from services import DomainError


def tool(name, description, properties, required=()):
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
    }}


def text(description):
    return {"type": "string", "description": description}


def choice(values):
    return {"type": "string", "enum": values}


TITLE = text("任务名称，去除首尾空白后1至100字符")
COURSE = text("课程名称，1至60字符")
DUE = text("日期，格式YYYY-MM-DD")
DRAFT_ID = text("用户已确认的草稿ID；首次调用不要提供")

TOOLS = [
    tool("get_assignments", "查询课程作业，只返回数据库真实记录，无匹配时返回空列表", {
        "course": text("课程名称，可选"),
        "due_before": DUE,
        "status": choice(["all", "pending", "submitted"]),
    }),
    tool("get_tasks", "查询用户待办任务及完成情况", {
        "status": choice(["all", "pending", "done"]),
        "course": text("课程名称，可选"),
        "priority": choice(["all", "low", "normal", "high"]),
    }),
    tool("create_task", "创建待办。首次调用只生成待确认草稿，不写数据库；用户确认后携带draft_id再次调用才真正写入", {
        "title": TITLE,
        "course": COURSE,
        "due_at": DUE,
        "priority": choice(["low", "normal", "high"]),
        "draft_id": DRAFT_ID,
    }, ["title", "course", "due_at"]),
]

SCHEMAS = {
    item["function"]["name"]: item["function"]["parameters"] for item in TOOLS
}

DATE_FIELDS = {"due_before", "due_at"}


def validate_args(name, args):
    if name not in SCHEMAS:
        raise ValueError("未知工具")
    if not isinstance(args, dict):
        raise ValueError("参数必须是JSON对象")
    schema = SCHEMAS[name]
    properties = schema["properties"]
    extra = set(args) - set(properties)
    if extra:
        raise ValueError("包含未定义的参数：" + "、".join(sorted(extra)))
    missing = set(schema["required"]) - set(args)
    if missing:
        raise ValueError("缺少必要参数：" + "、".join(sorted(missing)))

    for key, value in list(args.items()):
        rule = properties[key]
        if rule["type"] == "string" and not isinstance(value, str):
            raise ValueError(f"{key}必须是字符串")
        if "enum" in rule and value not in rule["enum"]:
            raise ValueError(f"{key}取值不合法")
        if key == "title":
            cleaned = value.strip()
            if not 1 <= len(cleaned) <= 100:
                raise ValueError("任务名称长度应为1至100字符")
            args[key] = cleaned
        if key == "course":
            cleaned = value.strip()
            if name == "create_task" and not cleaned:
                raise ValueError("课程名称不能为空")
            if cleaned and len(cleaned) > 60:
                raise ValueError("课程名称长度应为1至60字符")
            args[key] = cleaned
        if key in DATE_FIELDS and value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError(f"{key}应为YYYY-MM-DD格式")
            date.fromisoformat(value)
        if key == "due_at" and not value:
            raise ValueError("截止日期不能为空，请先向用户确认日期")
        if key == "draft_id" and not value:
            raise ValueError("draft_id不能为空")


def _create_task(service, gate, args):
    draft_id = args.get("draft_id", "")
    payload = {
        "title": args["title"],
        "course": args["course"],
        "due_at": args["due_at"],
        "priority": args.get("priority", "normal"),
    }
    if not draft_id:
        existing = service.find_duplicate(
            payload["title"], payload["course"], payload["due_at"]
        )
        if existing:
            return {
                "ok": False,
                "code": "duplicate",
                "message": "已存在相同的未完成任务，未生成新草稿",
                "existing": existing,
            }
        for draft in gate.pending() + gate.confirmed():
            if draft.payload == payload:
                return {
                    "ok": False,
                    "code": "confirmation_required",
                    "draft_id": draft.id,
                    "preview": draft.payload,
                    "message": f"已存在相同草稿，draft_id={draft.id}，尚未写入数据库。"
                               "请等待用户明确确认；确认后原样使用该 draft_id 调用 create_task。",
                }
        draft = gate.propose(payload)
        return {
            "ok": False,
            "code": "confirmation_required",
            "draft_id": draft.id,
            "preview": payload,
            "message": f"尚未写入数据库。draft_id={draft.id} 是8位十六进制字符串，"
                       "不是 status 或 code 字段。请向用户展示预览并等待明确确认；"
                       "确认后原样携带该 draft_id 再次调用 create_task。",
        }

    draft = gate.require_confirmed(draft_id)
    if draft.payload != payload:
        return {
            "ok": False,
            "code": "draft_mismatch",
            "message": "参数与已确认草稿不一致，请重新生成草稿并确认",
            "preview": draft.payload,
        }
    data = service.create_task(**payload)
    gate.mark_consumed(draft_id)
    return {"ok": True, "status": "created", "data": data}


def execute_tool(service, gate, name, arguments):
    try:
        args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)
        validate_args(name, args)
    except json.JSONDecodeError as exc:
        return {"ok": False, "code": "bad_arguments", "message": f"参数不是合法JSON：{exc}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "code": "invalid_arguments", "message": str(exc)}

    try:
        if name == "get_assignments":
            data = service.get_assignments(
                course=args.get("course", ""),
                due_before=args.get("due_before", ""),
                status=args.get("status", "all"),
            )
            return {"ok": True, "status": "ok", "count": len(data), "data": data}
        if name == "get_tasks":
            data = service.get_tasks(
                status=args.get("status", "all"),
                course=args.get("course", ""),
                priority=args.get("priority", "all"),
            )
            return {"ok": True, "status": "ok", "count": len(data), "data": data}
        return _create_task(service, gate, args)
    except DraftError as exc:
        drafts = gate.pending() + gate.confirmed()
        return {
            "ok": False,
            "code": "confirmation_required",
            "message": str(exc),
            "draft_ids": [draft.id for draft in drafts],
            "hint": "draft_id 必须从结果的 draft_id 字段原样复制，不能使用 status、code 或 pending_confirmation",
        }
    except DomainError as exc:
        return {"ok": False, "code": exc.code, "message": exc.message}
    except TimeoutError:
        return {"ok": False, "code": "timeout", "message": "工具执行超时，未返回结果"}
    except sqlite3.Error:
        logging.exception("数据库操作失败")
        return {"ok": False, "code": "database_error", "message": "数据库操作失败，未完成写入"}
    except Exception:
        logging.exception("工具执行异常")
        return {"ok": False, "code": "tool_error", "message": "工具执行失败，未完成操作"}
