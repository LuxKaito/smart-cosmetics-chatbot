"""Định nghĩa MỘT lần của bốn MCP server stdio: `.mcp.json` (IDE / trợ lý) và `chatbot mcp-check` cùng đọc từ đây.

Giá trị dạng `${BIEN:-mac_dinh}` giống cú pháp của `.mcp.json`: IDE tự thay bằng biến môi trường (hoặc mặc định),
còn `chatbot mcp-check` thay bằng cấu hình của ứng dụng (`.env`). `render_mcp_json()` sinh nội dung `.mcp.json`.
"""
from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from chatbot.core.config import REPO_ROOT, get_settings
from chatbot.mcp.client import McpClient, require_toolbox, stdio_server

_VAR = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


@dataclass(frozen=True)
class ServerSpec:
    name: str
    command: str
    args: tuple[str, ...]
    env: dict[str, str] = field(default_factory=dict)
    smoke_tool: str = ""                                    # tool chỉ đọc để gọi thử
    smoke_args: Callable[[], dict] = dict


def _booking_smoke_args() -> dict:
    day = datetime.now(get_settings().booking.tz) + timedelta(days=3)
    return {"service_code": "soi_da", "date": day.date().isoformat()}


# Giá trị sau `:-` là mặc định của stack docker-compose.yml trên máy dev (IDE dùng khi không có biến môi trường tương ứng).
SERVERS: tuple[ServerSpec, ...] = (
    ServerSpec(
        "neo4j", "uvx", ("neo4j-mcp-server",),
        env={
            "NEO4J_MCP_URI": "${NEO4J_URI:-bolt://127.0.0.1:7687}",
            "NEO4J_MCP_USERNAME": "${NEO4J_USERNAME:-neo4j}",
            "NEO4J_MCP_PASSWORD": "${NEO4J_PASSWORD:-12345678}",
            "NEO4J_MCP_DATABASE": "${NEO4J_DATABASE:-neo4j}",
            "NEO4J_MCP_READ_ONLY": "true",
            "NEO4J_MCP_TELEMETRY": "false",
        },
        smoke_tool="read-cypher",
        smoke_args=lambda: {"query": "MATCH (p:Product) RETURN count(p) AS products"},
    ),
    ServerSpec(
        "redis", "uvx", ("-qq", "--from", "redis-mcp-server@latest", "redis-mcp-server", "--url",
                         "${REDIS_URL:-redis://:12345678@127.0.0.1:6379/0}"),
        smoke_tool="dbsize",
    ),
    ServerSpec(
        "postgres", "backend/mcp-toolbox/toolbox.exe",
        ("--config", "backend/mcp-toolbox/tools.yaml", "--stdio"),
        smoke_tool="get_my_orders",
        smoke_args=lambda: {"customer_id": "KH0169", "limit": 2},
    ),
    ServerSpec(
        "booking", "uv", ("run", "--directory", "backend", "python", "-m", "chatbot.mcp_servers.booking.server"),
        env={"PYTHONIOENCODING": "utf-8"},
        smoke_tool="find_consultation_slots",
        smoke_args=_booking_smoke_args,
    ),
)


def render_mcp_json() -> dict:
    """Nội dung `.mcp.json` ở gốc repo: đường dẫn tính từ gốc repo, biến môi trường dạng `${BIEN:-mac_dinh}`."""
    servers = {}
    for spec in SERVERS:
        entry: dict = {"type": "stdio", "command": spec.command, "args": list(spec.args)}
        if spec.env:
            entry["env"] = dict(spec.env)
        servers[spec.name] = entry
    return {"mcpServers": servers}


def _runtime_values() -> dict[str, str]:
    """Giá trị của cấu hình ứng dụng cho các biến xuất hiện trong định nghĩa (`.env` thắng mặc định của `.mcp.json`)."""
    s = get_settings()
    return {"NEO4J_URI": s.neo4j_uri, "NEO4J_USERNAME": s.neo4j_username, "NEO4J_PASSWORD": s.neo4j_password,
            "REDIS_URL": s.redis_url}


def expand(text: str, values: dict[str, str]) -> str:
    """Thay `${BIEN:-mac_dinh}`: `values`, rồi biến môi trường, rồi mặc định."""
    return _VAR.sub(lambda m: values.get(m[1]) or os.environ.get(m[1]) or m[2] or "", text)


def open_client(spec: ServerSpec) -> McpClient:
    values = _runtime_values()
    command = str(REPO_ROOT / spec.command) if "/" in spec.command else spec.command        # đường dẫn tính từ gốc repo
    env = {k: expand(v, values) for k, v in spec.env.items()}
    if spec.name == "postgres":                             # file chạy theo hệ điều hành + kết nối lấy từ POSTGRES_RO_URI
        command, env = str(require_toolbox()), {**env, **get_settings().toolbox_env}
    return McpClient(spec.name, stdio_server(command, [expand(a, values) for a in spec.args], env))


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def check_server(spec: ServerSpec) -> CheckResult:
    """Bắt tay MCP qua stdio, liệt kê tool, gọi thử một tool chỉ đọc."""
    client = None
    try:
        client = open_client(spec)
        tools = client.list_tools()
        if spec.smoke_tool not in tools:
            return CheckResult(spec.name, False, f"không có tool {spec.smoke_tool} (server công bố: {tools})")
        args = spec.smoke_args()
        text = " ".join(client.call(spec.smoke_tool, args).split())
        return CheckResult(spec.name, True, f"{len(tools)} tool · {spec.smoke_tool} -> {text[:120]}")
    except Exception as exc:
        return CheckResult(spec.name, False, f"{type(exc).__name__}: {exc}")
    finally:
        if client is not None:
            client.close()
            time.sleep(0.5)                                 # để tiến trình con kịp thoát trước server kế tiếp

