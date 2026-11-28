"""Lệnh dòng lệnh của backend; `chatbot --help` liệt kê các lệnh (chat, migrate, prepare-data, seed, build-kg, sync-kg, mcp-check…)."""
from __future__ import annotations

import json
import sys
import uuid
from typing import Annotated

import typer

from chatbot.core.config import get_settings
from chatbot.core.logging import configure_logging


class _Utf8Typer(typer.Typer):
    """Console Windows mặc định cp1252: đổi stdout / stderr sang UTF-8 trước khi in bất cứ gì (kể cả --help)."""

    def __call__(self, *args, **kwargs):
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8")
        return super().__call__(*args, **kwargs)


app = _Utf8Typer(help="Chatbot tư vấn mỹ phẩm — lệnh vận hành backend.", no_args_is_help=True, add_completion=False)


@app.callback()
def _setup() -> None:
    configure_logging(json=False)


@app.command()
def chat(
    customer: Annotated[str | None, typer.Option(help="mã khách đã đăng nhập, ví dụ KH0169 (bỏ trống = khách vãng lai)")] = None,
    thread: Annotated[str | None, typer.Option(help="thread_id của cuộc hội thoại (mặc định: sinh mới)")] = None,
    ask: Annotated[list[str] | None, typer.Option(help="hỏi một câu rồi thoát; lặp lại --ask để hỏi nhiều lượt trong cùng thread")] = None,
) -> None:
    """Chat với agent trên terminal."""
    from chatbot.agent.features import features
    from chatbot.chat.service import get_chat_service

    settings = get_settings()
    print("Đang dựng agent…", flush=True)
    service = get_chat_service()
    print(f"Sẵn sàng · lớp tính năng: {', '.join(sorted(features())) or '(chỉ agent lõi)'} · model {settings.chat_model}")
    thread_id = thread or f"{customer or 'guest'}-{uuid.uuid4().hex[:8]}"

    def turn(question: str) -> None:
        result = service.run_turn(question, customer, thread_id)
        for call in result.tool_calls:
            print(f"  🔧 {call['name']}({json.dumps(call['args'], ensure_ascii=False)[:140]})")
        print(f"\n[{customer or 'khách vãng lai'}] ❓ {question}\n" + "=" * 90 + f"\n{result.answer}\n" + "=" * 90 + "\n")

    if ask:
        for q in ask:
            turn(q)
    else:
        print("Gõ câu hỏi (Enter trống hoặc Ctrl+C để thoát).")
        try:
            while (q := input("\nBạn: ").strip()):
                turn(q)
        except (KeyboardInterrupt, EOFError):
            pass
    if settings.langsmith_tracing:
        from langchain_core.tracers.langchain import wait_for_all_tracers
        wait_for_all_tracers()                           # lệnh ngắn: chờ gửi hết trace trước khi thoát


@app.command("google-auth")
def google_auth() -> None:
    """Đăng nhập Google cho tài khoản shop — chạy MỘT LẦN, để đồng bộ lịch hẹn lên Google Calendar.

    Trước đó: tạo OAuth client loại "Desktop app" trong Google Cloud Console (bật Google Calendar API), tải file JSON về
    backend/secrets/google/client_secret.json. Lệnh mở trình duyệt để chủ shop đăng nhập đúng email cửa hàng trong trang Cài đặt
    (đọc qua BFF, SHOP_API_URL), lưu token vào backend/secrets/google/token.json, tạo lịch phụ cho lịch hẹn.
    Thư cho khách không đi qua tài khoản Google này: dịch vụ mail của cửa hàng gửi.
    """
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    from chatbot.booking.google_client import CALENDAR_API, CALENDAR_NAME, SCOPES
    from chatbot.core import shop_settings

    settings = get_settings()
    cfg = settings.booking
    if not cfg.oauth_client_file.exists():
        sys.exit(f"Chưa có {cfg.oauth_client_file}. Tạo OAuth client 'Desktop app' rồi tải file JSON về đúng đường dẫn này.")
    shop = shop_settings.current()
    if shop is None or not shop.shop.email:
        sys.exit(f"Chưa đọc được email cửa hàng từ {settings.shop_api_url}/shop (cài đặt cửa hàng). Bật BFF hoặc đặt SHOP_API_URL "
                 "(chạy ngoài Docker: http://localhost:3300/api/v1) rồi chạy lại.")
    shop_email = shop.shop.email
    flow = InstalledAppFlow.from_client_secrets_file(str(cfg.oauth_client_file), SCOPES)
    # access_type=offline + prompt=consent: luôn nhận refresh token để server tự làm mới, không phải đăng nhập lại
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent", login_hint=shop_email)

    email = build("oauth2", "v2", credentials=creds, cache_discovery=False).userinfo().get().execute().get("email", "")
    if email.lower() != shop_email.lower():
        sys.exit(f"Bạn vừa đăng nhập {email}, không phải tài khoản shop {shop_email}. "
                 "Không lưu token — hãy chạy lại và chọn đúng tài khoản.")
    cfg.token_file.parent.mkdir(parents=True, exist_ok=True)
    cfg.token_file.write_text(creds.to_json(), encoding="utf-8")
    print(f"✅ Đã lưu token của {email} -> {cfg.token_file}")

    meta = cfg.token_file.with_name("calendar.json")
    if cfg.calendar_id or meta.exists():
        print("✅ Lịch đặt hẹn đã được cấu hình — giữ nguyên.")
    else:
        cal = build(*CALENDAR_API, credentials=creds, cache_discovery=False).calendars().insert(
            body={"summary": CALENDAR_NAME, "timeZone": str(cfg.tz)}).execute()
        meta.write_text(json.dumps({"calendar_id": cal["id"], "summary": CALENDAR_NAME}, ensure_ascii=False), encoding="utf-8")
        print(f"✅ Đã tạo lịch '{CALENDAR_NAME}' trong Google Calendar của shop.")
    print("Xong. MCP server đặt lịch sẽ tự đồng bộ Google Calendar (BOOKING_NOTIFY_MODE=auto).")


@app.command("notify-retry")
def notify_retry() -> None:
    """Đồng bộ bù Google Calendar cho các lịch hẹn có calendar_status pending / failed (lịch đã xác nhận hoặc đã huỷ).
    Thư cho khách không gửi lại ở đây: dòng outbox do ai-bridge của cửa hàng phát."""
    from chatbot.booking.notify import retry_pending

    print(f"đã đồng bộ {retry_pending()} lịch hẹn còn nợ Google Calendar")


@app.command()
def migrate(
    database_url: Annotated[str | None, typer.Option("--database-url", help="mặc định: POSTGRES_URI (tài khoản admin)")] = None,
) -> None:
    """Dựng / nâng schema PostgreSQL (alembic upgrade head), rồi tạo database `langgraph` (nếu chưa có) và các bảng LangGraph trong đó."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    ini = Path(__file__).resolve().parents[2] / "alembic.ini"         # backend/alembic.ini
    cfg = Config(str(ini)) if ini.exists() else Config()
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent / "db" / "migrations"))
    if database_url:
        cfg.attributes["database_url"] = database_url
    command.upgrade(cfg, "head")
    print("Schema nghiệp vụ đã ở phiên bản mới nhất (alembic head).")

    from chatbot.db.checkpointer import ensure_database, make_checkpointer

    ensure_database()
    if make_checkpointer() is None:
        sys.exit("Không tạo được bảng LangGraph (xem cảnh báo ở trên) — kiểm tra LANGGRAPH_PG_URI và database `langgraph`.")
    print("Bảng checkpoint của LangGraph đã sẵn sàng.")


@app.command("skin-models")
def skin_models() -> None:
    """Kiểm tra model phát hiện mụn của chức năng Phân tích da. Model do dự án tự huấn luyện (ml/skin/) và đi kèm mã nguồn
    ở backend/models/skin/ nên KHÔNG cần tải; đặt một tệp cùng tên vào SKIN_MODEL_DIR để thử model khác."""
    from chatbot.skin.models import BUNDLED_DIR, MODEL_FILE

    override = get_settings().skin_model_dir / MODEL_FILE
    path = override if override.exists() else BUNDLED_DIR / MODEL_FILE
    if not path.exists():
        sys.exit(f"Thiếu model {path}. Huấn luyện lại theo ml/skin/README.md rồi chép best.onnx vào đó.")
    print(f"Model phát hiện mụn: {path} ({path.stat().st_size / 1e6:.1f} MB)")


@app.command("build-image-index")
def build_image_index(
    workers: Annotated[int, typer.Option("--workers", min=1, max=8, help="số luồng tải ảnh song song")] = 4,
) -> None:
    """Dựng chỉ mục tìm sản phẩm bằng ảnh: tải ảnh sản phẩm của kho (đệm, chạy lại chỉ tải ảnh mới), tính vector DINOv2, bỏ
    ảnh dùng chung cho nhiều sản phẩm, ghi PRODUCT_IMAGE_DIR/index.npz. Chạy lại sau khi đổi dữ liệu sản phẩm."""
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from chatbot.vision.products import build_index

    settings = get_settings()
    with ConnectionPool(settings.postgres_uri, kwargs={"row_factory": dict_row}, min_size=1, max_size=2, open=True) as pool:
        stats = build_index(pool, settings.product_image_dir, workers=workers)
    print(f"Chỉ mục ảnh sản phẩm: {stats['images']} ảnh / {stats['products']} sản phẩm, bỏ {stats['shared_dropped']} ảnh dùng "
          f"chung (tải mới {stats['downloaded']}, lỗi {stats['failed']}) -> {settings.product_image_dir}")


@app.command("prepare-data")
def prepare_data(
    source: Annotated[str | None, typer.Option("--source", help="JSON catalog Lâm Thảo (mặc định data/LamThao_Data.json)")] = None,
    fetch_images: Annotated[bool, typer.Option("--fetch-images", help="hỏi web Lâm Thảo ảnh của biến thể còn thiếu (cache vào data/)")] = False,
) -> None:
    """Làm sạch + bổ sung catalog Lâm Thảo và ánh xạ lại đơn hàng mẫu -> data/seed/ (chạy trước `seed`)."""
    from pathlib import Path

    from chatbot.seeding.prepare import prepare

    prepare(Path(source) if source else None, fetch_images=fetch_images)


@app.command()
def seed(
    database_url: Annotated[str | None, typer.Option("--database-url", help="mặc định: POSTGRES_URI (tài khoản admin)")] = None,
    seed_dir: Annotated[str | None, typer.Option("--seed-dir", help="thư mục chứa Excel + customers.json + orders.json (mặc định data/seed)")] = None,
) -> None:
    """Nạp Excel + JSON mẫu vào PostgreSQL (upsert theo khoá nghiệp vụ, chạy lại được)."""
    from chatbot.seeding.postgres_loader import seed as run_seed

    run_seed(database_url, seed_dir)


@app.command("build-kg")
def build_kg(
    neo4j_uri: Annotated[str | None, typer.Option("--neo4j-uri", help="mặc định: NEO4J_URI")] = None,
    skip_embeddings: Annotated[bool, typer.Option("--skip-embeddings", help="chỉ dựng đồ thị + Product.text, không nhúng")] = False,
    limit_embeddings: Annotated[int | None, typer.Option("--limit-embeddings", min=1, help="chỉ nhúng N sản phẩm đầu (kiểm thử)")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="xác nhận XOÁ SẠCH đồ thị đích trước khi dựng lại")] = False,
    drop_memory: Annotated[bool, typer.Option("--drop-memory", help="chấp nhận xoá cả trí nhớ dài hạn của khách (node Episode / UserFact) "
                                                                    "đang có trong đồ thị đích")] = False,
) -> None:
    """Dựng knowledge graph Neo4j từ PostgreSQL. XOÁ SẠCH đồ thị đích trước khi nạp — cần --yes.
    Đồ thị đích đang có trí nhớ dài hạn của khách thì lệnh từ chối chạy, trừ khi có thêm --drop-memory."""
    from chatbot.knowledge import graph_build

    target = neo4j_uri or get_settings().neo4j_uri
    with graph_build.make_graph(target) as graph:
        nodes, memory_nodes = graph_build.count_nodes(graph), graph_build.count_memory_nodes(graph)
    print(f"Đích: {target} — hiện có {nodes} node, trong đó {memory_nodes} node trí nhớ dài hạn của khách (Episode / UserFact); "
          "lệnh này sẽ XOÁ TOÀN BỘ rồi nạp lại.")
    if memory_nodes and not drop_memory:
        sys.exit(f"Chưa xoá gì. {memory_nodes} node trí nhớ dài hạn của khách sẽ mất nếu dựng lại: "
                 "chạy lại với --yes --drop-memory nếu chấp nhận mất chúng.")
    if not yes:
        sys.exit("Chưa xoá gì. Chạy lại với --yes để xác nhận.")
    graph_build.build_knowledge_graph(neo4j_uri, skip_embeddings=skip_embeddings, limit_embeddings=limit_embeddings,
                                      drop_memory=drop_memory)


@app.command("sync-kg")
def sync_kg(
    codes: Annotated[str, typer.Option("--codes", help="các mã sản phẩm cách nhau bằng dấu phẩy, ví dụ SP000001,SP000002 (tối đa 200)")],
) -> None:
    """Cập nhật knowledge graph cho vài sản phẩm từ PostgreSQL (thuộc tính, quan hệ, Product.text, embedding) — KHÔNG xoá đồ thị,
    giữ nguyên trí nhớ dài hạn của khách. Sản phẩm ngừng kinh doanh (is_active = false) thôi được gợi ý."""
    import re

    from chatbot.knowledge.incremental import MAX_PRODUCTS, ProductNameConflict, sync_products
    from chatbot.schemas.internal import PRODUCT_ID_PATTERN

    ids = [c.strip() for c in codes.split(",") if c.strip()]
    bad = [c for c in ids if not re.fullmatch(PRODUCT_ID_PATTERN, c)]
    if not ids or bad or len(set(ids)) > MAX_PRODUCTS:
        sys.exit(f"Mã không hợp lệ: {', '.join(bad)}" if bad else f"Cần 1..{MAX_PRODUCTS} mã sản phẩm dạng SP000001.")
    try:
        result = sync_products(ids)
    except ProductNameConflict as exc:
        sys.exit(str(exc))
    print(json.dumps(result, ensure_ascii=False))


@app.command("mcp-check")
def mcp_check() -> None:
    """Kiểm tra bốn MCP server trong `.mcp.json`: bắt tay, liệt kê tool, gọi thử một tool chỉ đọc. Thoát mã 1 nếu có server lỗi."""
    from chatbot.mcp.servers import SERVERS, check_server

    failed = 0
    for spec in SERVERS:
        result = check_server(spec)
        print(f"{'✅' if result.ok else '❌'} {result.name:<9} {result.detail}", flush=True)
        failed += not result.ok
    sys.exit(1 if failed else 0)


@app.command("check-keys")
def check_keys(
    prune: Annotated[bool, typer.Option("--prune", help="xoá khỏi .env các key bị từ chối / sai (giữ key chỉ hết hạn mức)")] = False,
) -> None:
    """Thử từng key Gemini bằng một lời gọi sinh văn bản ngắn trên model của Advisor và Evaluator. Chỉ in số thứ tự + trạng thái,
    không in key. Key hết hạn mức (429) vẫn còn dùng được sau giờ làm mới nên KHÔNG bị xoá."""
    from chatbot.core.config import REPO_ROOT
    from chatbot.llm.factory import make_gemini
    from chatbot.llm.key_pool import is_denied_error, is_quota_error

    settings = get_settings()
    keys = list(dict.fromkeys([*settings.google_api_keys, settings.google_api_key]))
    keys = [k for k in keys if k]
    dead = []
    for n, key in enumerate(keys, 1):
        states = []
        for model in dict.fromkeys([settings.gemini_chat_model, settings.evaluator_model]):
            try:
                make_gemini(0.0, model=model, api_key=key, timeout=30, max_retries=0).invoke("Trả lời đúng một chữ: ok")
                states.append(f"{model}: dùng được")
            except Exception as exc:
                if is_denied_error(exc):
                    states.append(f"{model}: BỊ TỪ CHỐI / KEY SAI")
                    dead.append(key)
                    break
                states.append(f"{model}: {'hết hạn mức (429)' if is_quota_error(exc) else type(exc).__name__}")
        print(f"key #{n}: " + " · ".join(states), flush=True)
    print(f"{len(keys) - len(dead)}/{len(keys)} key còn dùng được.")
    if prune and dead:
        env = REPO_ROOT / ".env"
        lines = env.read_text(encoding="utf-8").splitlines()
        alive = [k for k in settings.google_api_keys if k not in dead]
        for i, line in enumerate(lines):
            if line.startswith("GOOGLE_API_KEYS="):
                lines[i] = "GOOGLE_API_KEYS=" + ",".join(alive)
            elif line.startswith("GOOGLE_API_KEY=") and line.split("=", 1)[1].strip() in dead and alive:
                lines[i] = "GOOGLE_API_KEY=" + alive[0]
        env.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Đã xoá {len(dead)} key hỏng khỏi .env (còn {len(alive)} key trong GOOGLE_API_KEYS).")
