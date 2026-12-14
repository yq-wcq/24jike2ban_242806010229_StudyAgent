"""存储层：只负责建表与数据读写，不含业务判断。"""

import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course TEXT NOT NULL,
    title TEXT NOT NULL,
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    course TEXT NOT NULL,
    due_date TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL DEFAULT 'normal',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);
"""


class StudyStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn:
            with conn:
                conn.executescript(SCHEMA)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def _query(self, sql, values=()):
        with closing(self.connect()) as conn:
            rows = conn.execute(sql, values).fetchall()
            return [dict(row) for row in rows]

    def list_assignments(self, course="", due_before="", status="all"):
        clauses, values = [], []
        if course:
            clauses.append("course = ?")
            values.append(course)
        if due_before:
            clauses.append("due_date <= ?")
            values.append(due_before)
        if status != "all":
            clauses.append("status = ?")
            values.append(status)
        sql = "SELECT * FROM assignments"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY due_date, id"
        return self._query(sql, values)

    def list_tasks(self, status="all", course="", priority="all"):
        clauses, values = [], []
        if status != "all":
            clauses.append("status = ?")
            values.append(status)
        if course:
            clauses.append("course = ?")
            values.append(course)
        if priority != "all":
            clauses.append("priority = ?")
            values.append(priority)
        sql = "SELECT * FROM tasks"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id"
        return self._query(sql, values)

    def find_pending_task(self, title, course, due_date):
        rows = self._query(
            "SELECT * FROM tasks WHERE title = ? AND course = ? "
            "AND due_date = ? AND status = 'pending' ORDER BY id LIMIT 1",
            (title, course, due_date),
        )
        return rows[0] if rows else None

    def add_task(self, title, course, due_date, priority):
        with closing(self.connect()) as conn:
            with conn:
                cursor = conn.execute(
                    "INSERT INTO tasks (title, course, due_date, priority, status, created_at) "
                    "VALUES (?, ?, ?, ?, 'pending', datetime('now', 'localtime'))",
                    (title, course, due_date, priority),
                )
                row = conn.execute(
                    "SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
                return dict(row)

    def count_tasks(self):
        with closing(self.connect()) as conn:
            return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]

    def count_assignments(self):
        with closing(self.connect()) as conn:
            return conn.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]

    def seed_assignments(self, rows):
        with closing(self.connect()) as conn:
            with conn:
                conn.executemany(
                    "INSERT INTO assignments (course, title, due_date, status, description) "
                    "VALUES (?, ?, ?, ?, ?)",
                    rows,
                )

    def seed_tasks(self, rows):
        with closing(self.connect()) as conn:
            with conn:
                conn.executemany(
                    "INSERT INTO tasks (title, course, due_date, priority, status, created_at) "
                    "VALUES (?, ?, ?, ?, ?, datetime('now', 'localtime'))",
                    rows,
                )
