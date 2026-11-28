"""Cửa vào duy nhất tới Neo4j và model embedding. Mỗi tài nguyên được tạo ở LẦN GỌI ĐẦU rồi dùng lại cho cả tiến trình;
import module này không mở kết nối và không nạp model. Cả tiến trình dùng MỘT driver Neo4j (của `get_graph()`): vector store
mượn lại driver đó, và `close_graph()` đóng nó khi tiến trình dừng."""
from functools import lru_cache

from langchain_neo4j import Neo4jGraph, Neo4jVector

from chatbot.core.config import get_settings


@lru_cache
def get_graph() -> Neo4jGraph:
    settings = get_settings()
    return Neo4jGraph(
        url=settings.neo4j_uri, username=settings.neo4j_username, password=settings.neo4j_password,
        enhanced_schema=True,   # schema kèm ví dụ/enum — chỉ để in ra; chatbot KHÔNG cho LLM sinh Cypher
        sanitize=True,          # loại list/embedding quá dài khỏi kết quả trả về LLM
        # 300 s: SET Product.text cho 6.463 node mất ~13 s khi máy rảnh, >30 s khi Neo4j bận
        # (TransactionTimedOutClientConfiguration). Tool chat chỉ tốn vài ms nên trần cao không ảnh hưởng độ trễ.
        timeout=300,
    )


@lru_cache
def get_embeddings():
    from chatbot.knowledge.embeddings import load_embeddings

    return load_embeddings()


@lru_cache
def embedding_dim() -> int:
    return len(get_embeddings().embed_query("kem dưỡng ẩm cho da khô"))


@lru_cache
def get_vector_store() -> Neo4jVector:
    from chatbot.knowledge.retriever import build_vector_store

    return build_vector_store(get_embeddings(), get_graph())


def close_graph() -> None:
    """Đóng driver Neo4j dùng chung nếu nó đã được mở. Gọi khi server dừng."""
    if get_graph.cache_info().currsize:
        get_graph().close()
        get_vector_store.cache_clear()
        get_graph.cache_clear()
