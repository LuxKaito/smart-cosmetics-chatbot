"""Trợ lý tư vấn mỹ phẩm: agent LangChain trên knowledge graph Neo4j, PostgreSQL và Redis.

Việc duy nhất gói làm lúc import là đưa cấu hình mà thư viện ngoài tự đọc từ môi trường (GOOGLE_API_KEY, LANGSMITH_*,
HF_TOKEN, LANGGRAPH_STRICT_MSGPACK) ra `os.environ`. Phải làm ở đây vì langgraph đọc biến của nó ngay lúc được import.
Không kết nối database, không nạp model, không gọi LLM.
"""
from chatbot.core.config import export_runtime_env

export_runtime_env()
