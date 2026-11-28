"""Danh mục hội thoại: tiêu đề + thời điểm cập nhật của từng hội thoại, theo chủ thể (bảng `chat_threads`).

Chỉ là mục lục cho giao diện ("Gần đây"): nội dung vẫn ở checkpointer. Mọi thao tác chỉ đụng tới dòng của đúng `owner`.
"""
from __future__ import annotations

TITLE_MAX = 80


def make_title(message: str) -> str:
    text = " ".join((message or "").split())
    return text if len(text) <= TITLE_MAX else text[: TITLE_MAX - 1].rstrip() + "…"


class ThreadIndex:
    def __init__(self, pool):
        self._pool = pool

    def touch(self, owner: str, thread_id: str, message: str) -> None:
        """Hội thoại mới -> thêm dòng với tiêu đề là câu đầu tiên; hội thoại cũ -> chỉ cập nhật thời điểm."""
        with self._pool.connection() as conn:
            conn.execute(
                "INSERT INTO chat_threads (owner, thread_id, title) VALUES (%s, %s, %s) "
                "ON CONFLICT (owner, thread_id) DO UPDATE SET updated_at = now()",
                (owner, thread_id, make_title(message) or "Cuộc trò chuyện"))

    def list(self, owner: str, limit: int = 30) -> list[dict]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT thread_id, title, updated_at FROM chat_threads WHERE owner = %s ORDER BY updated_at DESC LIMIT %s",
                (owner, limit)).fetchall()
        return [{"thread_id": r["thread_id"], "title": r["title"], "updated_at": r["updated_at"].isoformat()} for r in rows]

    def delete(self, owner: str, thread_id: str) -> bool:
        with self._pool.connection() as conn:
            return conn.execute("DELETE FROM chat_threads WHERE owner = %s AND thread_id = %s", (owner, thread_id)).rowcount > 0
