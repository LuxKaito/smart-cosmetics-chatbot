import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from chatbot.api.deps import PoolDep
from chatbot.schemas.common import Health, Ready

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)


@router.get("/health", response_model=Health)
def health() -> Health:
    """Tiến trình còn sống. Không chạm vào dịch vụ nào."""
    return Health()


def _probe(name: str, fn) -> bool:
    try:
        fn()
        return True
    except Exception as exc:
        log.warning(f"ready: {name} không sẵn sàng ({type(exc).__name__})")
        return False


def _check_postgres(pool) -> None:
    with pool.connection(timeout=3) as conn:
        conn.execute("SELECT 1")


def _check_checkpointer(saver, durable_expected: bool) -> None:
    """PostgresSaver: database `langgraph` phải trả lời. Lớp `checkpoint` bật mà đang chạy bằng bộ nhớ tạm (chỉ có ở dev, khi
    database đó không dùng được lúc khởi động) cũng là chưa sẵn sàng: hội thoại và thẻ đang chờ sẽ mất khi khởi động lại."""
    pool = getattr(saver, "conn", None)
    if isinstance(pool, ConnectionPool):
        _check_postgres(pool)
    elif durable_expected:
        raise RuntimeError("đang lưu hội thoại bằng InMemorySaver thay cho PostgresSaver")


@router.get("/ready", response_model=Ready, responses={503: {"model": Ready}})
def ready(request: Request, pool: PoolDep):
    """PostgreSQL, Neo4j, Redis và nơi lưu hội thoại (checkpointer) đều ổn -> 200; thiếu một cái -> 503 (cùng thân, cờ tương ứng
    là false)."""
    results = {
        "postgres": _probe("postgres", lambda: _check_postgres(pool)),
        "neo4j": _probe("neo4j", request.state.neo4j.verify_connectivity),
        "redis": _probe("redis", request.state.redis.ping),
        "checkpointer": _probe("checkpointer", lambda: _check_checkpointer(request.state.checkpointer, request.state.durable_checkpoints)),
    }
    ok = all(results.values())
    return JSONResponse(Ready(status="ok" if ok else "degraded", **results).model_dump(), status_code=200 if ok else 503)
