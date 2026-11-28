"""`chatbot build-kg` trước một đồ thị đang có trí nhớ dài hạn của khách: từ chối chạy trừ khi có --drop-memory.
Mọi thứ chạm tới Neo4j đều là đồ giả — test này không bao giờ nối tới đồ thị thật."""
import logging

import pytest
from typer.testing import CliRunner

from chatbot.cli import app
from chatbot.knowledge import graph_build


class FakeGraph:
    def __init__(self, total: int, memory: int):
        self.total, self.memory, self.queries = total, memory, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def query(self, cypher, params=None):
        self.queries.append(cypher)
        assert "DELETE" not in cypher.upper(), cypher
        return [{"n": self.memory if "Episode" in cypher else self.total}]


@pytest.fixture()
def target(monkeypatch):
    """Đồ thị đích giả + ghi lại lần gọi dựng đồ thị; các hàm xoá / đọc nguồn thật bị chặn hẳn."""
    calls = []

    def install(total: int, memory: int) -> list:
        graph = FakeGraph(total, memory)
        monkeypatch.setattr(graph_build, "make_graph", lambda uri=None: graph)
        return calls

    def forbidden(*args, **kwargs):
        raise AssertionError("test không được chạm tới dữ liệu thật")

    monkeypatch.setattr(graph_build, "wipe", forbidden)
    monkeypatch.setattr(graph_build, "read_source", forbidden)
    monkeypatch.setattr(graph_build, "point_settings_at", forbidden)
    # lệnh CLI gắn handler ghi ra stdout của lần chạy; trả logger về như cũ để handler đó không sống sang test khác
    logger = logging.getLogger("chatbot")
    handlers, level, propagate = logger.handlers[:], logger.level, logger.propagate
    yield install
    logger.handlers[:], logger.propagate = handlers, propagate
    logger.setLevel(level)


def _record_builds(monkeypatch, calls):
    monkeypatch.setattr(graph_build, "build_knowledge_graph", lambda uri=None, **kwargs: calls.append(kwargs) or {})


def test_build_kg_refuses_when_memory_nodes_would_be_lost(target, monkeypatch):
    calls = target(total=9000, memory=7)
    _record_builds(monkeypatch, calls)
    result = CliRunner().invoke(app, ["build-kg", "--yes", "--neo4j-uri", "bolt://fake.invalid:7687"])
    assert result.exit_code == 1 and calls == []
    assert "7 node trí nhớ" in result.output and "--drop-memory" in result.output and "Chưa xoá gì" in result.output


def test_build_kg_runs_with_drop_memory_and_still_needs_yes(target, monkeypatch):
    calls = target(total=9000, memory=7)
    _record_builds(monkeypatch, calls)
    runner = CliRunner()
    only_flag = runner.invoke(app, ["build-kg", "--drop-memory", "--neo4j-uri", "bolt://fake.invalid:7687"])
    assert only_flag.exit_code == 1 and "--yes" in only_flag.output and calls == []
    done = runner.invoke(app, ["build-kg", "--yes", "--drop-memory", "--skip-embeddings", "--neo4j-uri", "bolt://fake.invalid:7687"])
    assert done.exit_code == 0, done.output
    assert calls == [{"skip_embeddings": True, "limit_embeddings": None, "drop_memory": True}]


def test_build_kg_without_memory_nodes_needs_only_yes(target, monkeypatch):
    calls = target(total=9000, memory=0)
    _record_builds(monkeypatch, calls)
    result = CliRunner().invoke(app, ["build-kg", "--yes", "--neo4j-uri", "bolt://fake.invalid:7687"])
    assert result.exit_code == 0, result.output
    assert calls == [{"skip_embeddings": False, "limit_embeddings": None, "drop_memory": False}]


def test_the_library_entry_point_enforces_the_same_rule(target):
    target(total=9000, memory=3)
    with pytest.raises(graph_build.MemoryWouldBeLost) as raised:        # dừng trước khi đọc nguồn hay xoá gì
        graph_build.build_knowledge_graph("bolt://fake.invalid:7687", echo=lambda *_: None)
    assert raised.value.count == 3 and "3 node trí nhớ" in str(raised.value) and "--drop-memory" in str(raised.value)


def test_memory_count_query_names_both_memory_labels():
    graph = FakeGraph(total=10, memory=4)
    assert graph_build.count_memory_nodes(graph) == 4
    assert "n:Episode" in graph.queries[0] and "n:UserFact" in graph.queries[0]
