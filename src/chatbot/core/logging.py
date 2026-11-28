"""Logging của ứng dụng. Server ghi JSON ra stdout (structlog); CLI ghi dòng gọn cho người đọc.

Mọi module dùng `logging.getLogger(__name__)`; các dòng theo dõi lượt chat (tầng nào trả lời, guard sinh lại, Evaluator chấm,
đổi key) đi qua logger `chatbot.*` ở mức INFO.
"""
from __future__ import annotations

import logging
import sys
import warnings

import structlog


def quiet_third_party() -> None:
    logging.getLogger("neo4j").setLevel(logging.ERROR)      # driver cảnh báo "nhãn chưa tồn tại" khi memory graph còn trống
    warnings.filterwarnings("ignore", message="Pydantic serializer warnings")   # tracer tuần tự hoá ToolRuntime.context


def configure_logging(*, json: bool = True, level: int = logging.INFO) -> None:
    """Gọi một lần ở điểm vào của tiến trình (CLI, lifespan của FastAPI)."""
    quiet_third_party()
    handler = logging.StreamHandler(sys.stdout)
    if json:
        shared = [structlog.contextvars.merge_contextvars, structlog.stdlib.add_log_level, structlog.stdlib.add_logger_name,
                  structlog.processors.TimeStamper(fmt="iso")]
        handler.setFormatter(structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                        structlog.processors.JSONRenderer(ensure_ascii=False)]))
    else:
        handler.setFormatter(logging.Formatter("  %(message)s"))
    logger = logging.getLogger("chatbot")
    logger.handlers[:] = [handler]
    logger.setLevel(level)
    logger.propagate = False
