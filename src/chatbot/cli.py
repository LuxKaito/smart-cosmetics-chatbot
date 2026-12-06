"""Lệnh dòng lệnh của backend; `chatbot --help` liệt kê các lệnh (chat, migrate, seed-data, seed, build-kg, sync-kg, mcp-check…)."""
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
    # Tool đặt lịch chuyển tiếp token khách cho cửa hàng: ký một token như BFF ký (cùng JWT_SECRET); chỉ được cửa hàng nhận
    # khi JWT_SECRET / JWT_ISSUER / JWT_AUDIENCE trùng CHATBOT_JWT_* của backend.
    token = None
    if customer:
        from chatbot.core.security import create_access_token
        token = create_access_token(customer)

    def turn(question: str) -> None:
        result = service.run_turn(question, customer, thread_id, customer_token=token)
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


@app.command()
def migrate(
    database_url: Annotated[str | None, typer.Option("--database-url", help="mặc định: POSTGRES_URI (tài khoản admin)")] = None,
) -> None:
    """Dựng / nâng schema PostgreSQL (alembic upgrade head), rồi tạo database `langgraph` (nếu chưa có) và các bảng LangGraph trong đó."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    ini = Path(__file__).resolve().parents[2] / "alembic.ini"         # <repo>/alembic.ini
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
    ở models/skin/ nên KHÔNG cần tải; đặt một tệp cùng tên vào SKIN_MODEL_DIR để thử model khác."""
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


def _dataset_choice(sample: bool, full: bool, version: str | None) -> bool:
    """True = bộ dữ liệu thử. Phải chọn đúng một trong --sample / --full (--version kéo theo --full)."""
    full = full or bool(version)
    if sample == full:
        raise typer.BadParameter("Chọn đúng một: --sample (bộ dữ liệu thử, có trong git) hoặc --full (bộ đầy đủ của backend).")
    return sample


@app.command()
def seed(
    sample: Annotated[bool, typer.Option("--sample", help="bộ dữ liệu thử sample-data/ (có trong git)")] = False,
    full: Annotated[bool, typer.Option("--full", help="bộ đầy đủ mới nhất trong data/seed-data/ của backend")] = False,
    version: Annotated[str | None, typer.Option("--version", help="phiên bản đầy đủ cụ thể, vd. v2026.12.02.1")] = None,
    database_url: Annotated[str | None, typer.Option("--database-url", help="mặc định: POSTGRES_URI (tài khoản admin)")] = None,
) -> None:
    """Nạp bộ dữ liệu (sản phẩm, biến thể, khách, đơn) vào PostgreSQL (upsert theo khoá nghiệp vụ, chạy lại được)."""
    from chatbot.seeding.postgres_loader import seed as run_seed

    run_seed(database_url, sample=_dataset_choice(sample, full, version), version=version)


@app.command("seed-data")
def seed_data(
    sample: Annotated[bool, typer.Option("--sample", help="bộ dữ liệu thử")] = False,
    full: Annotated[bool, typer.Option("--full", help="bộ đầy đủ mới nhất")] = False,
    version: Annotated[str | None, typer.Option("--version", help="phiên bản đầy đủ cụ thể")] = None,
) -> None:
    """Kiểm một bộ dữ liệu (đủ tệp, đúng sha256) và in ra; không tham số thì liệt kê các bộ có trên máy."""
    from chatbot.seeding.dataset import SAMPLE_DIR, describe, ensure_dataset, full_root, full_versions

    if not (sample or full or version):
        print(f"--sample: {describe(SAMPLE_DIR)}")
        versions = full_versions()
        print(f"--full:   {versions[-1]} (mới nhất) ở {full_root()}" if versions else f"--full:   chưa có ở {full_root()}")
        return
    print(describe(ensure_dataset(_dataset_choice(sample, full, version), version)))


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


@app.command("sync-kg-customers")
def sync_kg_customers(
    codes: Annotated[str | None, typer.Option("--codes", help="các mã khách cách nhau bằng dấu phẩy, ví dụ KH0470,KH0472")] = None,
    all_customers: Annotated[bool, typer.Option("--all", help="mọi khách trong PostgreSQL, rồi nạp lại hồ sơ soi da")] = False,
) -> None:
    """Cập nhật khách hàng + đơn hàng (PURCHASED, BOUGHT_TOGETHER) trong knowledge graph từ PostgreSQL — KHÔNG xoá đồ thị, giữ
    nguyên trí nhớ dài hạn. `--all` dùng để bù cho khách đăng ký / đặt hàng sau lần build-kg gần nhất."""
    import re

    from chatbot.knowledge import customer_sync

    if all_customers:
        ids = customer_sync.all_customer_ids()
    else:
        ids = [c.strip() for c in (codes or "").split(",") if c.strip()]
        bad = [c for c in ids if not re.fullmatch(customer_sync.CUSTOMER_ID_PATTERN, c)]
        if not ids or bad:
            sys.exit(f"Mã không hợp lệ: {', '.join(bad)}" if bad else "Cần --codes KH0001,... hoặc --all.")
    total = {"customers": 0, "orders": 0, "missing": [], "missing_products": []}
    for i in range(0, len(ids), customer_sync.MAX_CUSTOMERS):
        part = customer_sync.sync_customers(ids[i:i + customer_sync.MAX_CUSTOMERS])
        for key in total:
            total[key] += part[key]
    if all_customers:
        from chatbot.knowledge.client import get_graph
        from chatbot.skin.store import resync_graph

        total["skin_analyses"] = resync_graph(get_graph(), get_settings().postgres_uri)
    total["missing_products"] = sorted(set(total["missing_products"]))
    print(json.dumps(total, ensure_ascii=False))


@app.command("sync-min-price")
def sync_min_price() -> None:
    """Ghi giá "từ" (giá thấp nhất của các phân loại đang bán) lên mọi sản phẩm trong knowledge graph từ PostgreSQL. Chạy một lần
    sau khi nâng cấp; về sau build-kg / sync-kg tự ghi. Không xoá gì khác trong đồ thị."""
    from chatbot.knowledge.graph_build import sync_min_prices

    print(json.dumps({"products_with_min_price": sync_min_prices()}, ensure_ascii=False))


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
