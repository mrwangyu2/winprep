"""执行历史：data/logs/agent-<id>.md 运行记录的保存、列表、读取、删除与导出。

每条记录一个 Markdown 文件：可读正文 + 末尾「## 记录数据」里的 ```json 代码块。
列表与详情只解析该代码块；无法解析的旧文件不会出现在历史里。
保留最近 HISTORY_LIMIT 条，超出时在保存后删除最旧的记录。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .run_record import render_markdown

HISTORY_LIMIT = 50

_ID_RE = re.compile(r"^\d{20}$")
_JSON_BLOCK_RE = re.compile(r"```json\r?\n(.*?)\r?\n```", re.DOTALL)
_REQUIRED = (
    "id",
    "started_at",
    "finished_at",
    "duration_ms",
    "goal",
    "status",
    "result",
    "counts",
    "categories",
    "events",
)


class HistoryStore:
    def __init__(self, data_dir: Path, limit: int = HISTORY_LIMIT):
        self.logs_dir = Path(data_dir) / "logs"
        self.limit = limit

    # ------------------------------------------------------------ 写入
    def save(self, record: dict) -> bool:
        path = self._path(record.get("id"))
        if path is None:
            return False
        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(render_markdown(record), encoding="utf-8")
        except Exception:
            return False
        self._prune()
        return True

    def _prune(self) -> None:
        for record in self._all()[self.limit:]:
            path = self._path(record["id"])
            if path is None:
                continue
            try:
                path.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------ 读取
    @staticmethod
    def parse(text: str) -> dict | None:
        """从 Markdown 文本中取出记录数据；没有可用的数据块时返回 None。"""
        for raw in reversed(_JSON_BLOCK_RE.findall(text or "")):
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            if isinstance(record, dict) and all(key in record for key in _REQUIRED):
                return record
        return None

    def _path(self, record_id) -> Path | None:
        if not _ID_RE.match(str(record_id or "")):
            return None
        return self.logs_dir / f"agent-{record_id}.md"

    def _read(self, path: Path) -> dict | None:
        try:
            return self.parse(path.read_text(encoding="utf-8"))
        except OSError:
            return None

    def _all(self) -> list[dict]:
        """全部可解析的记录，按开始时间倒序。"""
        if not self.logs_dir.is_dir():
            return []
        records = []
        for path in self.logs_dir.glob("agent-*.md"):
            record = self._read(path)
            if record is not None:
                records.append(record)
        records.sort(key=lambda r: (str(r.get("started_at")), str(r.get("id"))), reverse=True)
        return records

    # ------------------------------------------------------------ 查询
    def list(self) -> dict:
        """历史列表：摘要项（不含事件明细）+ 各结果的数量。"""
        records = self._all()
        counts = {"all": len(records), "completed": 0, "rejected": 0, "stopped": 0}
        items = []
        for record in records:
            result = record.get("result")
            if result in counts:
                counts[result] += 1
            items.append(
                {
                    "id": record["id"],
                    "started_at": record["started_at"],
                    "finished_at": record["finished_at"],
                    "duration_ms": record["duration_ms"],
                    "goal": record["goal"],
                    "summary": record.get("summary") or record["goal"],
                    "failed_count": int(record.get("failed_count") or 0),
                    "status": record["status"],
                    "result": result,
                    "counts": record["counts"],
                    "event_count": len(record["events"]),
                    "categories": [
                        {"title": cat["title"], "state": cat.get("state", "pending")}
                        for cat in record["categories"]
                    ],
                }
            )
        return {"items": items, "total": len(items), "counts": counts, "limit": self.limit}

    def get(self, record_id) -> dict | None:
        path = self._path(record_id)
        if path is None or not path.is_file():
            return None
        return self._read(path)

    def export(self, record_id) -> dict | None:
        """返回可直接另存的 Markdown：{filename, content}。"""
        path = self._path(record_id)
        if path is None or not path.is_file():
            return None
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            return None
        return {"filename": f"winprep-agent-{record_id}.md", "content": content}

    # ------------------------------------------------------------ 删除
    def delete(self, record_id) -> bool:
        path = self._path(record_id)
        if path is None or not path.is_file():
            return False
        try:
            path.unlink()
        except OSError:
            return False
        return True

    def clear(self) -> int:
        """删除全部运行记录文件（含无法解析的旧文件），返回删除数量。"""
        if not self.logs_dir.is_dir():
            return 0
        removed = 0
        for path in self.logs_dir.glob("agent-*.md"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        return removed
