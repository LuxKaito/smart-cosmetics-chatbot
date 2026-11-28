"""/api/v1/skin — phân tích da bằng ảnh: phân tích, câu hỏi bổ sung, routine theo yêu cầu, báo cáo, hành trình.

Hàm route là `def` (không async): phân tích ảnh tốn CPU ~1-2 giây nên FastAPI chạy chúng trong threadpool, không chặn
vòng lặp sự kiện. Khách vãng lai cũng phân tích được (hồ sơ giữ tạm, gắn với token của họ); đăng nhập rồi gọi `/claim` thì
kết quả chuyển vào tài khoản.
"""
from __future__ import annotations

import json
import logging

import jwt
from fastapi import APIRouter, Query, Request, Response

from chatbot.api.deps import CustomerIdDep, IdentityDep, PoolDep
from chatbot.api.images import image_bytes
from chatbot.core.errors import AppError
from chatbot.core.security import identity_from_token
from chatbot.knowledge.client import get_graph
from chatbot.schemas.skin import SkinAnswersIn, SkinClaimIn, SkinImageIn, SkinRoutineIn
from chatbot.skin import progress, store
from chatbot.skin.analysis import ImageError, UnsafeImageError, analyze_photos
from chatbot.skin.classify import QUESTIONS, acne_overview
from chatbot.skin.quality import QualityError

router = APIRouter(prefix="/skin", tags=["skin"])
log = logging.getLogger(__name__)


def _analyze(pool, owner: str, body: SkinImageIn, source: str) -> dict:
    photos = [(image_bytes(p.image), p.landmarks) for p in body.photos]

    def which(e: Exception) -> dict:                 # ảnh nào cần đổi (vị trí trong `photos`, đếm từ 0)
        return {"photo": e.photo} if hasattr(e, "photo") else {}

    try:
        analysis = analyze_photos(photos)
    except QualityError as e:
        raise AppError(f"QUALITY_{e.code.upper()}", e.message, 422, which(e)) from None
    except UnsafeImageError as e:
        raise AppError("UNSAFE_IMAGE", e.message, 422, which(e)) from None
    except ImageError as e:
        raise AppError("BAD_IMAGE", ImageError.message, 422, which(e)) from None
    except ValueError as e:
        raise AppError("BAD_LANDMARKS", f"{e} Bạn chụp lại giúp mình nhé.", 422, which(e)) from None
    except FileNotFoundError as e:
        log.error(str(e))
        raise AppError("SKIN_MODEL_MISSING", "Chức năng phân tích da đang bảo trì. Bạn thử lại sau nhé.", 503) from None
    draft = store.create_draft(pool, owner, source, analysis, {name: data for name, (data, _) in zip(analysis["names"], photos, strict=True)})
    return _with_questions(draft)


def _with_questions(row: dict) -> dict:
    row["acne_overview"] = acne_overview(row["acne_by_region"], row.get("measures"))
    row["question_items"] = [{"id": q, "text": QUESTIONS[q]["text"],
                              "options": [{"value": v, "label": label} for v, label in QUESTIONS[q]["options"]]}
                             for q in row["questions"]]
    return row


# Phân tích (tải ảnh trên chính máy đang dùng)
@router.post("/analyses")
def create_analysis(body: SkinImageIn, identity: IdentityDep, pool: PoolDep):
    """Phân tích 1–3 ảnh -> bản nháp (vùng, dấu hiệu mụn, độ bóng dầu, câu hỏi cần hỏi). Ảnh không đạt / không phải ảnh da ->
    422 kèm lời nhắc và `photo` (vị trí ảnh lỗi); khi đó không lưu gì."""
    return _analyze(pool, identity.subject, body, body.source)


@router.post("/analyses/claim")
def claim_analyses(body: SkinClaimIn, customer_id: CustomerIdDep, pool: PoolDep):
    """Khách vừa đăng nhập: nhận các lần phân tích đã làm khi còn là khách vãng lai (chứng minh bằng token vãng lai cũ)."""
    try:
        guest, guest_customer = identity_from_token(body.guest_token)
    except jwt.InvalidTokenError:
        raise AppError("INVALID_TOKEN", "Phiên khách vãng lai đã hết hạn nên không chuyển được kết quả.", 422) from None
    if guest_customer is not None:
        raise AppError("INVALID_TOKEN", "Token này không phải của khách vãng lai.", 422)
    return {"claimed": store.claim(pool, get_graph(), guest, customer_id)}


@router.post("/analyses/{analysis_id}/answers")
def answer_analysis(analysis_id: str, body: SkinAnswersIn, identity: IdentityDep, pool: PoolDep, request: Request):
    """Câu trả lời bổ sung -> kết luận loại da và vấn đề da; lưu và đồng bộ cho chatbot. Routine CHƯA được dựng: khách bấm
    "Xây dựng routine" thì gọi `/routine`."""
    final = store.finalize_analysis(pool, get_graph(), identity.subject, analysis_id, dict(body.answers),
                                    explain=getattr(request.state, "skin_explain", None), keep_photos=body.keep_photos)
    if final is None:
        raise AppError("NOT_FOUND", "Không tìm thấy lần phân tích da này.", 404)
    return final


@router.post("/analyses/{analysis_id}/routine")
def build_routine(analysis_id: str, body: SkinRoutineIn, identity: IdentityDep, pool: PoolDep):
    """Khách bấm "Xây dựng routine": routine sáng / tối / hằng tuần theo kết quả, tránh thành phần khách từng báo dị ứng.
    Gọi lại (ví dụ đổi ngân sách) thì dựng lại."""
    try:
        final = store.build_routine(pool, get_graph(), identity.subject, analysis_id, body.max_price)
    except ValueError:
        raise AppError("NOT_FINAL", "Bạn trả lời ba câu hỏi về da trước, rồi mới xây dựng routine được.", 409) from None
    if final is None:
        raise AppError("NOT_FOUND", "Không tìm thấy lần phân tích da này.", 404)
    return final


@router.get("/analyses")
def list_analyses(identity: IdentityDep, pool: PoolDep):
    """Hành trình da: các lần phân tích đã hoàn tất, mới nhất trước."""
    return {"analyses": store.list_for(pool, identity.subject), "last_outline": store.latest_outline(pool, identity.subject)}


# Khai báo TRƯỚC `/analyses/{analysis_id}` để "progress" không bị hiểu là một mã lần phân tích.
@router.get("/analyses/progress")
def analyses_progress(identity: IdentityDep, pool: PoolDep, request: Request):
    """Nhận xét tiến triển cho Hành trình da: `{text, source}`; chưa đủ hai lần hoàn tất -> `text: null`.
    Chỉ so hai lần cùng mô hình và cùng kiểu lấy hình. Lưu đệm 24 giờ theo nội dung so sánh."""
    f = progress.facts(store.progress_rows(pool, identity.subject))
    if f is None:
        return {"text": None, "source": None}
    cache, key = request.state.redis, progress.cache_key(identity.subject, f)
    try:
        cached = cache.get(key)
    except Exception:                              # Redis lỗi thì vẫn trả nhận xét, chỉ là không lưu đệm
        cached = None
    if cached:
        return json.loads(cached)
    text, source = progress.narrate(f, use_gemini=getattr(request.state, "skin_explain", None) is not None)
    out = {"text": text, "source": source}
    try:
        cache.set(key, json.dumps(out, ensure_ascii=False), ex=86400)
    except Exception:
        log.warning("skin progress: không lưu đệm được")
    return out


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: str, identity: IdentityDep, pool: PoolDep):
    row = store.get(pool, identity.subject, analysis_id)
    if row is None:
        raise AppError("NOT_FOUND", "Không tìm thấy lần phân tích da này.", 404)
    return _with_questions(row)


@router.get("/analyses/{analysis_id}/photo")
def get_photo(analysis_id: str, identity: IdentityDep, pool: PoolDep,
              pose: str = Query("front", pattern="^(front|left|right|close-[1-3])$")):
    """Ảnh đã lưu theo tên (`front` mặc định; `left` / `right` / `close-1`…, xem `photos` của lần phân tích). Không có -> 404."""
    data = store.photo(pool, identity.subject, analysis_id, pose)
    if data is None:
        raise AppError("NOT_FOUND", "Lần phân tích này không có ảnh ở góc đó.", 404)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: str, identity: IdentityDep, pool: PoolDep):
    """Xoá lần phân tích (kể cả ảnh đã lưu và bản trong knowledge graph)."""
    if not store.delete(pool, get_graph(), identity.subject, analysis_id):
        raise AppError("NOT_FOUND", "Không tìm thấy lần phân tích da này.", 404)
    return Response(status_code=204)
