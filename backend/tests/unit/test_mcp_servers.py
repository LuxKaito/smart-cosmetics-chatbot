"""Định nghĩa MCP server: `.mcp.json` ở gốc repo khớp `chatbot.mcp.servers`, cách thay `${BIEN:-mac_dinh}`, và MCP Toolbox
(file chạy tải riêng, kết nối lấy từ cấu hình)."""
import json
import os
import re

import pytest

from chatbot.agent.tools import _shared
from chatbot.core.config import BACKEND_DIR, REPO_ROOT
from chatbot.mcp import client as mcp_client
from chatbot.mcp.servers import SERVERS, check_server, expand, render_mcp_json


def test_mcp_json_matches_the_server_definitions():
    assert json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8")) == render_mcp_json()
    assert [s.name for s in SERVERS] == ["neo4j", "redis", "postgres", "booking"]


def test_expand_prefers_values_then_environment_then_default(monkeypatch):
    monkeypatch.delenv("MCP_TEST_VAR", raising=False)
    assert expand("x-${MCP_TEST_VAR:-fallback}", {}) == "x-fallback"
    monkeypatch.setenv("MCP_TEST_VAR", "from-env")
    assert expand("${MCP_TEST_VAR:-fallback}", {}) == "from-env"
    assert expand("${MCP_TEST_VAR:-fallback}", {"MCP_TEST_VAR": "given"}) == "given"


def test_a_missing_toolbox_binary_is_reported_with_what_to_download_and_where(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_client, "TOOLBOX_DIR", tmp_path)
    monkeypatch.setattr(mcp_client, "_clients", {})
    expected = tmp_path / ("toolbox.exe" if os.name == "nt" else "toolbox")
    assert mcp_client.toolbox_binary() == expected
    with pytest.raises(FileNotFoundError) as missing:
        mcp_client.client("postgres")
    message = str(missing.value)
    assert str(expected) in message and f"v{mcp_client.TOOLBOX_VERSION}" in message and "docs/1-cai-dat-va-van-hanh.md" in message and "đơn hàng" in message

    result = check_server(next(s for s in SERVERS if s.name == "postgres"))       # `chatbot mcp-check` in ra đúng lý do
    assert result.ok is False and "docs/1-cai-dat-va-van-hanh.md" in result.detail and str(expected) in result.detail

    answer = _shared._mcp("postgres", "get_my_orders", {"customer_id": "KH0169", "limit": 1})      # tool đơn hàng: lỗi nói thật
    assert answer.startswith("LỖI HỆ THỐNG (FileNotFoundError)")
    expected.write_bytes(b"")
    assert mcp_client.require_toolbox() == expected


def test_toolbox_config_reads_its_connection_from_the_environment():
    text = (BACKEND_DIR / "mcp-toolbox" / "tools.yaml").read_text(encoding="utf-8")
    source = text.split("---")[0]
    assert re.search(r"^host: \$\{TOOLBOX_PG_HOST:[^}]+\}$", source, re.M) and re.search(r"^port: \$\{TOOLBOX_PG_PORT:5433\}$", source, re.M)
    assert re.search(r"^user: \$\{TOOLBOX_PG_USER:chatbot_ro\}$", source, re.M)
    assert re.search(r"^password: \$\{TOOLBOX_PG_PASSWORD:[^}]+\}$", source, re.M)
    assert mcp_client.TOOLBOX_VERSION in source
