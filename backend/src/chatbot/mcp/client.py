"""Cầu nối đồng bộ tới MCP server bằng `mcp.Client` của SDK MCP chính thức.

`MCP_BOOKING_URL` / `MCP_TOOLBOX_URL` để trống -> stdio (backend tự chạy server như tiến trình con); có URL -> Streamable HTTP.
Agent chạy đồng bộ còn client MCP là async: mỗi server giữ một phiên sống trên một event loop nền, `call()` gửi coroutine sang
loop đó rồi chờ kết quả. Tool phía agent là wrapper cục bộ gọi qua đây để chèn `customer_id` từ `runtime.context`, không để tham
số này nằm trong schema mà LLM thấy.
"""
from __future__ import annotations

import asyncio
import atexit
import os
import sys
import threading
from pathlib import Path

from mcp import Client, StdioServerParameters

from chatbot.core.config import BACKEND_DIR, REPO_ROOT, child_process_env, get_settings

TOOLBOX_DIR = BACKEND_DIR / "mcp-toolbox"
TOOLBOX_VERSION = "1.12.0"                                   # bản MCP Toolbox mà backend/mcp-toolbox/tools.yaml được viết cho


def toolbox_binary() -> Path:
    """File chạy của MCP Toolbox (Google) theo hệ điều hành. File này không nằm trong repo: tải riêng theo docs/1-cai-dat-va-van-hanh.md."""
    return TOOLBOX_DIR / ("toolbox.exe" if os.name == "nt" else "toolbox")


def require_toolbox() -> Path:
    """Đường dẫn file chạy MCP Toolbox, hoặc lỗi nói rõ phải tải gì về đâu khi chưa có file."""
    binary = toolbox_binary()
    if not binary.is_file():
        raise FileNotFoundError(
            f"Chưa có MCP Toolbox ở {binary}. Tool đơn hàng (MCP server `postgres`) cần file này: tải bản v{TOOLBOX_VERSION} "
            "cho hệ điều hành của máy rồi đặt vào đúng đường dẫn trên — xem docs/1-cai-dat-va-van-hanh.md, mục 7.")
    return binary


def stdio_server(command: str, args: list[str], env: dict | None = None) -> StdioServerParameters:
    """Cách chạy một MCP server như tiến trình con: thư mục làm việc là gốc repo, stdout ép UTF-8."""
    return StdioServerParameters(command=command, args=args, cwd=str(REPO_ROOT), env=child_process_env(env))


class McpToolError(Exception):
    """Server trả kết quả `is_error: true` — nội dung là thông báo để agent chuyển lại cho khách."""


class McpClient:
    """Một phiên tới một MCP server. `target` là URL (Streamable HTTP) hoặc `StdioServerParameters` (tiến trình con)."""

    def __init__(self, name: str, target: StdioServerParameters | str):
        self.name = name
        self._target = target
        self._loop: asyncio.AbstractEventLoop | None = None
        self._session: Client | None = None
        self._stop: asyncio.Event | None = None
        self._lock = threading.Lock()
        self._error: BaseException | None = None

    async def _main(self, ready: threading.Event) -> None:
        try:
            async with Client(self._target) as session:
                self._session, self._stop = session, asyncio.Event()
                ready.set()
                await self._stop.wait()
        except BaseException as exc:                      # server không khởi động / không nối được -> báo cho luồng gọi
            self._error = exc
        finally:
            self._session = None
            ready.set()

    def _ensure(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            self._error, ready = None, threading.Event()
            self._loop = asyncio.new_event_loop()
            threading.Thread(target=self._loop.run_until_complete, args=(self._main(ready),),
                             name=f"mcp-{self.name}", daemon=True).start()
            if not ready.wait(60) or self._session is None:
                raise RuntimeError(f"Không nối được tới MCP server '{self.name}': {self._error!r}")

    def _submit(self, make_request, timeout: float):
        """Chạy một request trên loop nền. Lỗi đường truyền thì đóng phiên để lần gọi kế tiếp tự nối lại (server vừa khởi động
        lại). Quá hạn thì giữ phiên: request có thể vẫn đang chạy ở server, đóng phiên stdio lúc này là dừng nó giữa chừng."""
        self._ensure()
        try:
            return asyncio.run_coroutine_threadsafe(make_request(self._session), self._loop).result(timeout)
        except TimeoutError:
            raise
        except Exception:
            self.close()
            raise

    def list_tools(self) -> list[str]:
        return [t.name for t in self._submit(lambda session: session.list_tools(), 30).tools]

    def call(self, tool: str, args: dict, timeout: float = 45) -> str:
        """Gọi một tool, trả phần text. Kết quả lỗi nghiệp vụ (`is_error`) -> McpToolError."""
        res = self._submit(lambda session: session.call_tool(tool, args), timeout)
        text = "\n".join(c.text for c in res.content if getattr(c, "type", "") == "text")
        if res.is_error:
            raise McpToolError(text)
        return text

    def close(self) -> None:
        if self._loop is not None and self._stop is not None and self._session is not None:
            self._loop.call_soon_threadsafe(self._stop.set)


def _target(name: str) -> StdioServerParameters | str:
    """Nơi nối tới của hai MCP server mà agent dùng, theo cấu hình."""
    settings = get_settings()
    if name == "booking":
        return settings.mcp_booking_url or stdio_server(sys.executable, ["-m", "chatbot.mcp_servers.booking.server"])
    if name == "postgres":       # Google MCP Toolbox: SQL cố định, role chatbot_ro chỉ đọc (backend/mcp-toolbox/tools.yaml)
        return settings.mcp_toolbox_url or stdio_server(str(require_toolbox()), ["--config", str(TOOLBOX_DIR / "tools.yaml"), "--stdio"],
                                                        env=settings.toolbox_env)
    raise KeyError(name)


_clients: dict[str, McpClient] = {}


def client(name: str) -> McpClient:
    """Một phiên cho mỗi server trong cả tiến trình, mở ở lần gọi đầu tiên."""
    if name not in _clients:
        _clients[name] = McpClient(name, _target(name))
        atexit.register(_clients[name].close)
    return _clients[name]
