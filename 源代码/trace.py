"""轨迹记录：JSONL 或内存，用于验收与评估证据。"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


class JsonlTracer:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, kind, **fields):
        record = {
            "ts": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
            "event": kind,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


class MemoryTracer:
    def __init__(self):
        self.events = []

    def event(self, kind, **fields):
        self.events.append({"event": kind, **fields})
