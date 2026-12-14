"""业务层：实现真实业务规则，不依赖模型、命令行或工具描述。"""

from datetime import date


class DomainError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class StudyService:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def _check_date(value, field, allow_empty=False):
        if not value:
            if allow_empty:
                return ""
            raise DomainError("invalid_date", f"{field}不能为空，格式应为YYYY-MM-DD")
        if len(value) != 10:
            raise DomainError("invalid_date", f"{field}必须是YYYY-MM-DD格式")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise DomainError("invalid_date", f"{field}不是合法日期：{value}")
        return value

    def get_assignments(self, course="", due_before="", status="all"):
        if status not in ("all", "pending", "submitted"):
            raise DomainError("invalid_status", "作业状态只能是all、pending或submitted")
        due_before = self._check_date(
            due_before, "due_before", allow_empty=True
        ) if due_before else ""
        return self.store.list_assignments(
            course=course.strip(), due_before=due_before, status=status
        )

    def get_tasks(self, status="all", course="", priority="all"):
        if status not in ("all", "pending", "done"):
            raise DomainError("invalid_status", "任务状态只能是all、pending或done")
        if priority not in ("all", "low", "normal", "high"):
            raise DomainError("invalid_priority", "优先级只能是all、low、normal或high")
        return self.store.list_tasks(
            status=status, course=course.strip(), priority=priority
        )

    def find_duplicate(self, title, course, due_at):
        return self.store.find_pending_task(title.strip(), course.strip(), due_at)

    def create_task(self, title, course, due_at, priority="normal"):
        title = title.strip()
        course = course.strip()
        if not 1 <= len(title) <= 100:
            raise DomainError("invalid_title", "任务名称去除首尾空白后应为1至100字符")
        if not 1 <= len(course) <= 60:
            raise DomainError("invalid_course", "课程名称去除首尾空白后应为1至60字符")
        due_at = self._check_date(due_at, "due_at")
        if priority not in ("low", "normal", "high"):
            raise DomainError("invalid_priority", "优先级只能是low、normal或high")
        existing = self.find_duplicate(title, course, due_at)
        if existing:
            raise DomainError("duplicate", "已存在相同的未完成任务，未重复创建")
        return self.store.add_task(title, course, due_at, priority)

    def count_tasks(self):
        return self.store.count_tasks()
