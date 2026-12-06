"""Lưu hồ sơ phân tích da: PostgreSQL là nguồn ghi (bảng `skin_analyses`), Neo4j giữ bản tóm tắt để agent đọc.

Mọi hàm nhận `owner` của phiên gọi (mã khách hoặc `guest:<id>`): lần phân tích của người khác coi như không tồn tại.
Ảnh chỉ giữ khi khách đồng ý (`keep_photos`), và được mã hoá lại nên mất EXIF / GPS. Hồ sơ của khách vãng lai giữ
`SKIN_GUEST_TTL_HOURS` giờ, không vào knowledge graph; khi khách đăng nhập, `claim()` chuyển các lần đã hoàn tất sang tài khoản.
"""
from __future__ import annotations

import io
import secrets
from datetime import datetime

from psycopg.types.json import Jsonb

from chatbot.core.config import get_settings
from chatbot.core.security import customer_id_of
from chatbot.knowledge.cypher.skin import DELETE_SKIN_ANALYSIS, UPSERT_SKIN_ANALYSIS
from chatbot.skin import allergies
from chatbot.skin.analysis import decode_image
from chatbot.skin.classify import finalize, result_level
from chatbot.skin.photo_store import get_photo_store, photo_key
from chatbot.skin.routine import build_skin_routine, routine_concerns

MODEL_VERSION = "mediapipe-face-landmarker+luxberry-acne-types-yolo11n-1280-v1+luxberry-wrinkle-unet-r34-v1+redness-lab-v1+rules-v5+face-parsing-bisenet-r18-v1"
JSON_COLS = ("quality", "regions", "detections", "acne_by_region", "shine", "zones", "questions", "answers", "result",
             "routine", "outline")
SUMMARY_COLS = "analysis_id, created_at, status, source, photos, photo_consent, result, acne_by_region, measures"
POSES = ("front", "left", "right", "close-1", "close-2", "close-3")


def new_id(now: datetime | None = None) -> str:
    """SA-<ngày theo giờ cửa hàng>-<6 hex> (container chạy UTC nên không dùng giờ máy)."""
    return f"SA-{(now or datetime.now(get_settings().booking.tz)):%Y%m%d}-{secrets.token_hex(3)}"


def _remove_photos(owner: str, analysis_id: str, photos: list[str] | None = None) -> None:
    store = get_photo_store()
    for pose in photos or POSES:
        store.delete(photo_key(owner, analysis_id, pose))


def purge_drafts(pool, owner: str) -> int:
    """Bản nháp bỏ dở (chưa trả lời câu hỏi) không hiện ở đâu để khách tự xoá -> xoá khi khách bắt đầu lần phân tích mới."""
    with pool.connection() as conn:
        rows = conn.execute("DELETE FROM skin_analyses WHERE owner = %s AND status = 'draft' RETURNING analysis_id",
                            (owner,)).fetchall()
    for r in rows:
        _remove_photos(owner, r["analysis_id"])
    return len(rows)


def purge_expired(pool, max_age_hours: int | None = None) -> int:
    """Quá hạn thì xoá cả dòng lẫn ảnh: hồ sơ của khách vãng lai (không ai nhận về tài khoản) và bản nháp bỏ dở của mọi người
    (bản nháp còn giữ ảnh tạm dù khách chưa đồng ý lưu)."""
    hours = max_age_hours if max_age_hours is not None else get_settings().skin_guest_ttl_hours
    with pool.connection() as conn:
        rows = conn.execute("DELETE FROM skin_analyses WHERE (customer_id IS NULL OR status = 'draft') "
                            "AND created_at < now() - make_interval(hours => %s) RETURNING analysis_id, owner", (hours,)).fetchall()
    for r in rows:
        _remove_photos(r["owner"], r["analysis_id"])
    return len(rows)


def create_draft(pool, owner: str, source: str, analysis: dict, images: dict[str, bytes]) -> dict:
    """`images`: ảnh gốc theo tên lưu (front / left / right / close-N), đúng thứ tự khách gửi; có ít nhất một ảnh.
    Cột `photos` giữ thứ tự đó để giao diện ghép đúng ảnh với kết quả."""
    purge_drafts(pool, owner)
    purge_expired(pool)
    analysis_id = new_id()
    poses = [p for p in images if p in POSES]
    for pose in poses:
        buf = io.BytesIO()
        decode_image(images[pose]).save(buf, "JPEG", quality=88)     # mã hoá lại: bỏ EXIF / GPS
        get_photo_store().put(photo_key(owner, analysis_id, pose), buf.getvalue())
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO skin_analyses (analysis_id, owner, customer_id, source, photo_consent, photo_path, photos, outline, "
            "quality, regions, detections, acne_by_region, shine, zones, questions, measures, model_version) "
            "VALUES (%s, %s, %s, %s, FALSE, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (analysis_id, owner, customer_id_of(owner), source, photo_key(owner, analysis_id, poses[0]), Jsonb(poses),
             Jsonb(analysis["outline"]), Jsonb(analysis["quality"]), Jsonb(analysis["regions"]),
             Jsonb(analysis["detections"]), Jsonb(analysis["acne_by_region"]), Jsonb(analysis["shine"]),
             Jsonb(analysis["zones"]), Jsonb(analysis["questions"]), Jsonb(analysis.get("measures", {})), MODEL_VERSION))
    return get(pool, owner, analysis_id)


def get(pool, owner: str, analysis_id: str) -> dict | None:
    with pool.connection() as conn:
        row = conn.execute("SELECT * FROM skin_analyses WHERE analysis_id = %s AND owner = %s", (analysis_id, owner)).fetchone()
    return _public(row) if row else None


def progress_rows(pool, owner: str, limit: int = 30) -> list[dict]:
    """Các lần đã hoàn tất của `owner`, CŨ -> MỚI, đủ cột để xét hai lần có so sánh được không."""
    with pool.connection() as conn:
        rows = conn.execute("SELECT created_at, photos, model_version, result FROM skin_analyses WHERE owner = %s AND status = 'final' "
                            "ORDER BY created_at DESC LIMIT %s", (owner, limit)).fetchall()
    return rows[::-1]


def list_for(pool, owner: str, limit: int = 30) -> list[dict]:
    with pool.connection() as conn:
        rows = conn.execute(f"SELECT {SUMMARY_COLS} FROM skin_analyses WHERE owner = %s AND status = 'final' "
                            "ORDER BY created_at DESC LIMIT %s", (owner, limit)).fetchall()
    return [_summary(r) for r in rows]


def latest_outline(pool, owner: str) -> list | None:
    """Viền mặt của lần phân tích gần nhất — hiện mờ trên khung chụp để đặt đúng tư thế như lần trước."""
    with pool.connection() as conn:
        row = conn.execute("SELECT outline FROM skin_analyses WHERE owner = %s AND status = 'final' AND outline IS NOT NULL "
                           "ORDER BY created_at DESC LIMIT 1", (owner,)).fetchone()
    return row["outline"] if row else None


def finalize_analysis(pool, graph, owner: str, analysis_id: str, answers: dict, explain=None,
                      keep_photos: bool = False) -> dict | None:
    """Kết luận sau ba câu hỏi. KHÔNG dựng routine: routine chỉ dựng khi khách bấm "Xây dựng routine" (`build_routine`).
    `keep_photos` False (mặc định): xoá ảnh và viền mặt, chỉ giữ số liệu. Ảnh đã xoá thì trả lời lại cũng không có lại.
    `explain(result, routine) -> str | None`: lời giải thích do Gemini viết từ số liệu; không có / lỗi thì chỉ có `summary`."""
    row = get(pool, owner, analysis_id)
    if row is None:
        return None
    result = finalize(row["zones"], answers, row["acne_by_region"], row.get("measures"), row.get("quality"), row.get("photos"))
    text = explain(result, None) if explain else None
    if text:
        result["explanation"] = text
    keep = keep_photos and row["has_photo"]
    if not keep:
        _remove_photos(owner, analysis_id, row["photos"])
    with pool.connection() as conn:
        conn.execute("UPDATE skin_analyses SET status = 'final', answers = %s, result = %s, routine = NULL, photo_consent = %s, "
                     "photo_path = CASE WHEN %s THEN photo_path END, outline = CASE WHEN %s THEN outline END "
                     "WHERE analysis_id = %s AND owner = %s", (Jsonb(answers), Jsonb(result), keep, keep, keep, analysis_id, owner))
    final = get(pool, owner, analysis_id)
    if customer_id_of(owner):                                       # khách vãng lai không có nút Customer trong đồ thị
        sync_graph(graph, owner, final)
    return final


def build_routine(pool, graph, owner: str, analysis_id: str, max_price: int | None) -> dict | None:
    """Khách bấm "Xây dựng routine": dựng routine theo kết quả ĐÃ HOÀN TẤT (+ dị ứng của tài khoản), lưu, đồng bộ cho chatbot.
    None = không có lần phân tích này (hoặc của người khác); ValueError = chưa trả lời câu hỏi (chưa có kết quả)."""
    row = get(pool, owner, analysis_id)
    if row is None:
        return None
    if row["status"] != "final" or not row.get("result"):
        raise ValueError("not_final")
    routine = _routine_for(pool, graph, owner, row["result"], max_price)
    with pool.connection() as conn:
        conn.execute("UPDATE skin_analyses SET routine = %s, max_price = %s WHERE analysis_id = %s AND owner = %s",
                     (Jsonb(routine), max_price, analysis_id, owner))
    final = get(pool, owner, analysis_id)
    if customer_id_of(owner):
        sync_graph(graph, owner, final)
    return final


def _routine_for(pool, graph, owner: str, result: dict, max_price: int | None) -> dict:
    """Routine theo kết quả + NHỮNG THỨ KHÁCH ĐÃ BÁO DỊ ỨNG với trợ lý (chỉ khách đã đăng nhập mới có ghi nhớ)."""
    found = allergies.load(graph, customer_id_of(owner))
    routine = build_skin_routine(graph, result["skin_types"], routine_concerns(result), max_price,
                                 found.ingredients, found.product_ids)
    routine["notes"] = [*allergies.notes(found), *routine["notes"]]
    _attach_images(pool, routine)
    return routine


def delete(pool, graph, owner: str, analysis_id: str) -> bool:
    row = get(pool, owner, analysis_id)
    if row is None:
        return False
    with pool.connection() as conn:
        conn.execute("DELETE FROM skin_analyses WHERE analysis_id = %s AND owner = %s", (analysis_id, owner))
    _remove_photos(owner, analysis_id, row["photos"])
    graph.query(DELETE_SKIN_ANALYSIS, params={"analysis_id": analysis_id})
    return True


def photo(pool, owner: str, analysis_id: str, pose: str = "front") -> bytes | None:
    """JPEG đã lưu của đúng chủ; None khi không có lần phân tích / ảnh đó."""
    row = get(pool, owner, analysis_id)
    if not row or not row["has_photo"] or pose not in row["photos"]:
        return None
    return get_photo_store().get(photo_key(owner, analysis_id, pose))


def claim(pool, graph, guest: str, customer_id: str) -> int:
    """Khách vãng lai vừa đăng nhập: chuyển các lần ĐÃ HOÀN TẤT của `guest` (kèm ảnh) sang tài khoản, đồng bộ cho chatbot.
    Bản nháp của khách vãng lai bị xoá. Trả số lần đã chuyển."""
    purge_drafts(pool, guest)
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT analysis_id, photos, photo_consent FROM skin_analyses WHERE owner = %s AND customer_id IS NULL "
            "AND status = 'final' ORDER BY created_at", (guest,)).fetchall()
    for r in rows:
        analysis_id, photos = r["analysis_id"], (r["photos"] or ["front"]) if r["photo_consent"] else []
        for pose in photos:
            get_photo_store().move(photo_key(guest, analysis_id, pose), photo_key(customer_id, analysis_id, pose))
        with pool.connection() as conn:
            conn.execute("UPDATE skin_analyses SET owner = %s, customer_id = %s, photo_path = %s "
                         "WHERE analysis_id = %s AND owner = %s",
                         (customer_id, customer_id, photo_key(customer_id, analysis_id, photos[0]) if photos else None,
                          analysis_id, guest))
        row = get(pool, customer_id, analysis_id)
        if row.get("routine") and allergies.load(graph, customer_id):
            # Routine được dựng lúc còn là khách vãng lai nên chưa biết dị ứng của tài khoản -> dựng lại trước khi đưa cho chatbot.
            routine = _routine_for(pool, graph, customer_id, row["result"], row.get("max_price"))
            with pool.connection() as conn:
                conn.execute("UPDATE skin_analyses SET routine = %s WHERE analysis_id = %s", (Jsonb(routine), analysis_id))
            row = get(pool, customer_id, analysis_id)
        sync_graph(graph, customer_id, row)
    return len(rows)


# Neo4j
def routine_brief(routine: dict | None) -> list[str]:
    """Danh sách gọn "Sáng · Làm sạch: <tên>" để agent đọc được mà không cần Postgres."""
    out = []
    for part, label in (("am", "Sáng"), ("pm", "Tối"), ("weekly", "Hằng tuần")):
        for s in (routine or {}).get(part, []):
            out.append(f"{label} · {s['title']}: {s['primary']['product']} ({s['primary']['sale_price']:,}đ)".replace(",", "."))
    return out


def sync_graph(graph, customer_id: str, row: dict) -> None:
    from chatbot.knowledge import customer_sync

    customer_sync.ensure_customer(customer_id, graph=graph)         # khách đăng ký sau build-kg: chưa có node Customer
    result = row.get("result") or {}
    graph.query(UPSERT_SKIN_ANALYSIS, params={
        "customer_id": customer_id, "analysis_id": row["analysis_id"], "created_at": row["created_at"],
        "display_type": result.get("display_type"), "skin_types": result.get("skin_types", []),
        "concerns": [f"{c['label']} ({c['level']})" for c in result.get("concerns", [])],
        "acne_total": result.get("acne_total", 0),
        "acne_level": result_level(result),
        "summary": result.get("summary", ""), "routine": routine_brief(row.get("routine")),
        "notes": (row.get("routine") or {}).get("notes", []),
        "photo_notes": (result.get("capture") or {}).get("notes", []), "views": len(row.get("photos") or []) or 1,
    })


def resync_graph(graph, database_url: str) -> int:
    """Sau `build-kg` (xoá sạch đồ thị) — nạp lại mọi lần soi đã hoàn tất từ PostgreSQL."""
    import psycopg
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(database_url, row_factory=dict_row) as pg:
            rows = pg.execute("SELECT * FROM skin_analyses WHERE status = 'final' AND customer_id IS NOT NULL "
                              "ORDER BY created_at").fetchall()
    except psycopg.errors.UndefinedTable:
        return 0
    for r in rows:
        sync_graph(graph, r["customer_id"], _public(r))
    return len(rows)


# Định dạng trả ra API
def _attach_images(pool, routine: dict) -> None:
    ids = {p["product_id"] for part in ("am", "pm", "weekly") for s in routine[part]
           for p in (s["primary"], s["alternative"]) if p}
    if not ids:
        return
    with pool.connection() as conn:
        rows = conn.execute("SELECT product_id, image_url, product_url FROM products WHERE product_id = ANY(%s)",
                            (list(ids),)).fetchall()
    extra = {r["product_id"]: r for r in rows}
    for part in ("am", "pm", "weekly"):
        for s in routine[part]:
            for p in (s["primary"], s["alternative"]):
                if p:
                    p["image_url"] = (extra.get(p["product_id"]) or {}).get("image_url")
                    p["product_url"] = (extra.get(p["product_id"]) or {}).get("product_url")


def _public(row: dict) -> dict:
    out = {k: row[k] for k in row if k not in ("photo_path", "photo_consent", "customer_id", "owner")}
    out["created_at"] = row["created_at"].isoformat()
    out["has_photo"] = _has_photo(row)
    out["in_account"] = row.get("customer_id") is not None          # False = của khách vãng lai, mất nếu không đăng nhập
    return out


def _has_photo(row: dict) -> bool:
    """Còn ảnh để xem: bản nháp (ảnh tạm) hoặc lần đã hoàn tất mà khách đồng ý lưu. `photos` vẫn ghi các góc đã chụp."""
    return bool(row.get("photos")) and (row.get("status") == "draft" or bool(row.get("photo_consent")))


def _summary(row: dict) -> dict:
    result = row.get("result") or {}
    return {"analysis_id": row["analysis_id"], "created_at": row["created_at"].isoformat(), "source": row["source"],
            "has_photo": _has_photo(row), "photos": row["photos"], "display_type": result.get("display_type"),
            "skin_types": result.get("skin_types", []), "acne_total": result.get("acne_total", 0),
            "acne_level": result_level(result), "acne_by_region": row["acne_by_region"],
            "concerns": [{"id": c["id"], "label": c["label"], "level": c["level"]} for c in result.get("concerns", [])]}


__all__ = ["JSON_COLS", "POSES", "claim", "create_draft", "delete", "finalize_analysis", "get", "latest_outline", "list_for",
           "build_routine", "photo", "progress_rows", "purge_expired", "resync_graph", "routine_brief", "sync_graph"]
