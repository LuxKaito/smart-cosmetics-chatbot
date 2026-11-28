"""Import mọi module của gói `chatbot`; import không được mở kết nối, nạp model embedding, khởi chạy MCP server hay dựng LLM."""
import importlib
import pkgutil
import subprocess
import sys

import chatbot

MODULES = sorted(m.name for m in pkgutil.walk_packages(chatbot.__path__, "chatbot."))

# Chạy trong tiến trình riêng: các test khác trong cùng phiên có thể đã dùng tới tài nguyên thật.
LAZY_CHECK = """
import importlib, pkgutil, sys
import chatbot
for m in pkgutil.walk_packages(chatbot.__path__, "chatbot."):
    importlib.import_module(m.name)
from chatbot.agent.builder import get_agent
from chatbot.chat.service import _memory_pool, get_chat_service
from chatbot.knowledge.client import embedding_dim, get_embeddings, get_graph, get_vector_store
from chatbot.llm.factory import get_llm
from chatbot.llm.key_pool import _pools
from chatbot.mcp.client import _clients
from chatbot.booking.shop_client import booking_client
from chatbot.memory.queries import ensure_memory_schema
from chatbot.memory.writer import _extractors
import chatbot.db.checkpointer as checkpointer
cached = [get_agent, get_chat_service, _memory_pool, get_graph, get_embeddings, embedding_dim, get_vector_store, get_llm,
          booking_client, ensure_memory_schema, _extractors]
created = [f.__name__ for f in cached if f.cache_info().currsize]
assert not created, created
assert not _clients and not _pools and checkpointer._saver is None
assert "sentence_transformers" not in sys.modules and "torch" not in sys.modules
print("lazy-ok")
"""


def test_package_has_the_expected_modules():
    for name in ("chatbot.core.config", "chatbot.agent.builder", "chatbot.chat.service", "chatbot.knowledge.client",
                 "chatbot.knowledge.indexing", "chatbot.memory.writer", "chatbot.evaluator.service", "chatbot.db.checkpointer",
                 "chatbot.booking.shop_client", "chatbot.booking.views", "chatbot.mcp.client", "chatbot.mcp_servers.booking.server", "chatbot.cli"):
        assert name in MODULES


def test_every_module_imports():
    for name in MODULES:
        importlib.import_module(name)


def test_importing_the_package_creates_no_connection_model_or_subprocess():
    done = subprocess.run([sys.executable, "-c", LAZY_CHECK], capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0 and "lazy-ok" in done.stdout, done.stderr[-2000:]
