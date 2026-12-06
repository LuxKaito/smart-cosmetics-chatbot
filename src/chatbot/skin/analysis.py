"""Ghép các bước phân tích ảnh: giải mã -> xếp loại ảnh (thẳng / nghiêng / cận da) -> kiểm chất lượng -> vùng -> mụn ->
độ bóng dầu, độ đỏ, nếp nhăn (ảnh thẳng) -> suy luận vùng + câu hỏi.

Ảnh chỉ sống trong bộ nhớ của request; không ghi log, không gửi cho dịch vụ ngoài.
"""
from __future__ import annotations

import io
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from chatbot.skin import wrinkles
from chatbot.skin.classify import (
    NODULAR,
    NODULE_MAX_SIZE,
    NODULE_MIN,
    NODULE_SURE,
    SCAR_MAX_SIZE,
    SCAR_MIN,
    SCAR_SURE,
    SCARS,
    infer_zones,
    questions_needed,
)
from chatbot.skin.marks import detect_marks
from chatbot.skin.parsing import on_skin, skin_area
from chatbot.skin.quality import (
    MAX_PITCH,
    MAX_YAW,
    SIDE_MAX_PITCH,
    SIDE_MAX_YAW,
    QualityError,
    face_crop,
    measure_closeup,
    measure_quality,
    skin_mask,
)
from chatbot.skin.redness import redness_by_region
from chatbot.skin.regions import (
    REGIONS,
    U_ZONE,
    cut_off,
    face_box,
    face_outline,
    head_pose,
    region_masks,
    region_of,
    region_polygons,
    validate_landmarks,
)
from chatbot.skin.safety import UnsafeImageError, check_safe

MAX_PIXELS = 4096 * 4096
GLARE_V, GLARE_S = 0.92 * 255, 0.20 * 255            # điểm "lóa" = rất sáng VÀ gần như không màu (ngưỡng tuyệt đối)


class ImageError(Exception):
    code = "bad_image"
    message = "Không đọc được ảnh. Bạn chọn ảnh JPG hoặc PNG khác nhé."


def decode_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise ImageError()
        img = ImageOps.exif_transpose(img)            # trình duyệt đã xoay đúng; vẫn xoay theo EXIF cho chắc
        return img.convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise ImageError() from None


def shine_by_region(img: Image.Image, masks: dict[str, np.ndarray]) -> dict[str, float]:
    """Tỉ lệ điểm ảnh "lóa" (phản chiếu của lớp dầu) trong từng vùng."""
    hsv = np.asarray(img.convert("HSV"), dtype=np.float32)
    glare = (hsv[..., 2] >= GLARE_V) & (hsv[..., 1] <= GLARE_S)
    return {name: round(float(glare[m].mean()), 4) if m.any() else 0.0 for name, m in masks.items()}


def keep_detection(kind: str, score: float, size: float) -> bool:
    """Nhân mụn, sẩn, mủ: mọi khung mô hình trả về. Sẹo, nang / cục: chỉ khi đủ chắc và không to hơn tổn thương thật
    (`size` = cạnh dài khung / cạnh dài ảnh)."""
    if kind in SCARS:
        return score >= SCAR_MIN and size <= SCAR_MAX_SIZE
    if kind in NODULAR:
        return score >= NODULE_MIN and size <= NODULE_MAX_SIZE
    return True


def _acne_in_frame(img: Image.Image, xy: np.ndarray) -> tuple[list[dict], dict[str, int], dict[str, float]]:
    """Mụn trên MỘT khung hình: chạy trên vùng mặt ở độ phân giải gốc (không thu nhỏ) để giữ chi tiết nốt nhỏ.
    Trả (các nốt nằm trong vùng da, số nốt mỗi vùng, diện tích mỗi vùng so với khung mặt — vùng nào hiện rõ hơn thì lớn hơn)."""
    from chatbot.skin.models import get_detector

    W, H = img.size
    x1, y1, x2, y2 = face_box(xy, W, H)
    crop = img.crop((x1, y1, x2, y2))
    local = np.clip((xy * [W, H] - [x1, y1]) / [x2 - x1, y2 - y1], 0, 1)
    masks = region_masks(local, crop.width, crop.height)
    detector = get_detector()
    detections = []
    for bx1, by1, bx2, by2, score, cls in detector.detect(crop):
        if not keep_detection(detector.names[cls], score, max(bx2 - bx1, by2 - by1) / max(W, H)):
            continue
        region = region_of((bx1 + bx2) / 2 / crop.width, (by1 + by2) / 2 / crop.height, masks)
        if region is None:                            # ngoài vùng da (môi, mắt, tóc, nền) -> bỏ
            continue
        detections.append({"box": [round((bx1 + x1) / W, 4), round((by1 + y1) / H, 4),
                                   round((bx2 + x1) / W, 4), round((by2 + y1) / H, 4)],
                           "score": round(float(score), 3), "region": region, "kind": detector.names[cls]})
    counts = {r: sum(1 for d in detections if d["region"] == r and d["kind"] not in SCARS) for r in REGIONS}   # sẹo không phải mụn
    areas = {r: float(m.mean()) for r, m in masks.items()}
    return detections, counts, areas


def _kinds(detections: list[dict]) -> dict[str, int]:
    """Số tổn thương theo từng loại mà mô hình nhận ra (nhân mụn, sẩn, mụn mủ, nang, sẹo…)."""
    out: dict[str, int] = {}
    for d in detections:
        out[d["kind"]] = out.get(d["kind"], 0) + 1
    return out


_PARSE = object()                         # chưa phân vùng: tự chạy face parsing


def _marks(img: Image.Image, xy: np.ndarray | None, detections: list[dict], area=_PARSE) -> list[dict]:
    """Vết thâm đỏ / thâm đen (thử nghiệm) trên một ảnh, bỏ chỗ đã khoanh là nốt mụn. Ảnh cận (không điểm mốc): chỉ giữ
    vết có tâm nằm trên vùng da theo face parsing."""
    W, H = img.size
    boxes = [(x1 * W, y1 * H, x2 * W, y2 * H) for x1, y1, x2, y2 in (d["box"] for d in detections)]
    marks = detect_marks(img, xy, boxes)
    if xy is not None:
        return marks
    if area is _PARSE:
        area = skin_area(img)
    return [m for m in marks if on_skin(area, *np.asarray(m["outline"], dtype=float).mean(axis=0))]


Photo = tuple[bytes, list | None]          # (ảnh, 478 điểm mốc khuôn mặt — None khi là ảnh cận da)
CLOSEUP_NAMES = ("close-1", "close-2", "close-3")


def _closeup(img: Image.Image, area=_PARSE) -> dict:
    """Ảnh cận da: tìm mụn trên CẢ ảnh (mô hình chạy cả ảnh và chia ô như với khung mặt), chỉ giữ nốt nằm
    trên vùng da. Không có điểm mốc nên không biết vùng nào trên mặt: `region` = "closeup".
    Vùng da = mask màu da, trừ mày, mắt, tai, miệng, môi theo face parsing (không có mô hình thì chỉ mask màu da)."""
    from chatbot.skin.models import get_detector

    quality = measure_closeup(img)
    W, H = img.size
    if area is _PARSE:
        area = skin_area(img)
    mask = skin_mask(img) if area is None else skin_mask(img) & area
    detector = get_detector()
    detections = []
    for x1, y1, x2, y2, score, cls in detector.detect(img):
        if not keep_detection(detector.names[cls], score, max(x2 - x1, y2 - y1) / max(W, H)):
            continue
        cx, cy = int((x1 + x2) / 2), int((y1 + y2) / 2)
        if not mask[min(cy, H - 1), min(cx, W - 1)]:
            continue
        detections.append({"box": [round(x1 / W, 4), round(y1 / H, 4), round(x2 / W, 4), round(y2 / H, 4)],
                           "score": round(float(score), 3), "region": "closeup", "kind": detector.names[cls]})
    count = sum(1 for d in detections if d["kind"] not in SCARS)                                           # sẹo không phải mụn
    return {"quality": quality.as_dict(), "detections": detections, "count": count, "image_size": [W, H]}


def _pose(xy: np.ndarray | None) -> str | None:
    """front / left / right theo góc đầu; None = phân tích như ảnh cận da (không có điểm mốc, hoặc góc vượt giới hạn)."""
    if xy is None:
        return None
    yaw, pitch = head_pose(xy)
    if abs(yaw) <= MAX_YAW:
        return "front" if abs(pitch) <= MAX_PITCH else None
    if abs(yaw) > SIDE_MAX_YAW or abs(pitch) > SIDE_MAX_PITCH:
        return None
    return "left" if yaw > 0 else "right"


@contextmanager
def _photo(index: int):
    """Lỗi của một ảnh mang theo vị trí ảnh đó (`photo`, đếm từ 0) để báo khách đúng ảnh cần đổi."""
    try:
        yield
    except (ImageError, QualityError, UnsafeImageError, ValueError) as e:
        e.photo = index
        raise


def analyze_photos(photos: list[Photo]) -> dict:
    """Kết quả nháp từ 1–3 ảnh (chưa có câu trả lời). Chỉ dừng khi không đọc được ảnh (`ImageError`), ảnh nhạy cảm
    (`UnsafeImageError`), không thấy da (`QualityError`) hoặc điểm mốc sai (`ValueError`); lỗi mang `photo` = vị trí ảnh. Ảnh tối /
    mờ / mặt xa vẫn phân tích, vấn đề ghi ở `measures["photo_issues"]`.

    Ảnh thẳng (|yaw| <= MAX_YAW) cho đủ phép đo; ảnh nghiêng cho mụn theo vùng, mỗi bên má lấy từ ảnh thấy má đó rõ nhất; ảnh không
    có điểm mốc hoặc góc đầu vượt giới hạn được phân tích như ảnh cận da (số nốt trên cả ảnh). Mỗi ảnh còn có vết thâm ở
    `measures["marks"][tên ảnh]`. `names`: tên lưu của từng ảnh theo thứ tự gửi lên (front / left / right / close-N)."""
    front, sides, closeups, names = None, {}, [], []
    for index, (data, landmarks) in enumerate(photos):
        with _photo(index):
            img = decode_image(data)
            check_safe(img)                       # ảnh nhạy cảm: dừng cả lần phân tích, không lưu gì
            if landmarks is not None and cut_off(landmarks):
                landmarks = None                  # mặt bị cắt mất một phần: vùng mặt không đo được, phân tích như ảnh cận da
            xy = validate_landmarks(landmarks) if landmarks is not None else None
            pose = _pose(xy)
            if (pose == "front" and front) or pose in sides:
                pose = None                       # trùng góc với ảnh trước: phân tích như ảnh cận da
            if pose is None:
                closeups.append((img, index))
                names.append(CLOSEUP_NAMES[len(closeups) - 1])
                continue
        if pose == "front":
            front = (img, xy)
        else:
            sides[pose] = (img, xy)
        names.append(pose)

    measures: dict = {}
    marks: dict[str, list[dict]] = {}
    frames: dict[str, dict] = {}
    quality, regions, outline, detections, shine, image_size = None, {}, None, [], {}, None
    acne_by_region: dict[str, int] = {}
    if front:
        img, xy = front
        quality = measure_quality(img, xy).as_dict()
        detections, acne_by_region, areas = _acne_in_frame(img, xy)
        frames["front"] = {"counts": dict(acne_by_region), "areas": areas}
        crop, local = face_crop(img, xy)
        masks = region_masks(local, crop.width, crop.height)
        shine = shine_by_region(crop, masks)
        measures["redness"] = redness_by_region(crop, masks)
        wrinkle = wrinkles.measure(img, xy)
        if wrinkle:
            measures["wrinkles"] = wrinkle
        regions, outline, image_size = region_polygons(xy), face_outline(xy), list(img.size)
        marks["front"] = _marks(img, xy, detections)

    side_views = {}
    for pose, (img, xy) in sides.items():
        side_quality = measure_quality(img, xy)
        side_dets, side_counts, side_areas = _acne_in_frame(img, xy)
        frames[pose] = {"counts": side_counts, "areas": side_areas}
        side_views[pose] = {"detections": side_dets, "regions": region_polygons(xy), "quality": side_quality.as_dict(),
                            "image_size": list(img.size)}
        marks[pose] = _marks(img, xy, side_dets)
        quality = quality or side_quality.as_dict()
    cheek_view = {}
    if side_views:
        measures["sides"] = side_views
        if front:
            for cheek in U_ZONE:
                cheek_view[cheek] = max(frames, key=lambda name: frames[name]["areas"][cheek])
                acne_by_region[cheek] = frames[cheek_view[cheek]]["counts"][cheek]
        else:
            acne_by_region = {r: max(f["counts"][r] for f in frames.values()) for r in REGIONS}
    if len(frames) > 1 or (frames and not front):
        measures["acne_frames"] = {"totals": {name: sum(f["counts"].values()) for name, f in frames.items()},
                                   "by_region": {name: f["counts"] for name, f in frames.items()}, "cheek_view": cheek_view}

    if closeups:
        measures["closeups"] = []
        for n, (img, index) in enumerate(closeups):
            with _photo(index):
                area = skin_area(img)
                close = _closeup(img, area)
            measures["closeups"].append(close)
            marks[CLOSEUP_NAMES[n]] = _marks(img, None, close["detections"], area)
        quality = quality or measures["closeups"][0]["quality"]
    measures["marks"] = marks
    lesions = {"front": _kinds(detections)} if front else {}
    lesions.update({pose: _kinds(view["detections"]) for pose, view in side_views.items()})
    lesions.update({CLOSEUP_NAMES[n]: _kinds(c["detections"]) for n, c in enumerate(measures.get("closeups", []))})
    measures["lesions"] = lesions
    views = ([detections] if front else []) + [v["detections"] for v in side_views.values()] +         [c["detections"] for c in measures.get("closeups", [])]
    measures["sure_nodules"] = max((sum(1 for d in found if d["kind"] in NODULAR and d["score"] >= NODULE_SURE) for found in views),
                                   default=0)
    measures["sure_scars"] = max((sum(1 for d in found if d["kind"] in SCARS and d["score"] >= SCAR_SURE) for found in views), default=0)
    issues = {"front": (quality or {}).get("issues", []) if front else []}
    issues.update({pose: view["quality"]["issues"] for pose, view in side_views.items()})
    issues.update({CLOSEUP_NAMES[n]: c["quality"]["issues"] for n, c in enumerate(measures.get("closeups", []))})
    measures["photo_issues"] = {name: found for name, found in issues.items() if found}

    zones = infer_zones(shine)
    return {
        "names": names,
        "quality": quality,
        "regions": regions,
        "outline": outline,
        "detections": detections,
        "acne_by_region": acne_by_region,
        "shine": shine,
        "zones": zones,
        "questions": questions_needed(zones),
        "measures": measures,
        "image_size": image_size,
    }


__all__ = ["CLOSEUP_NAMES", "ImageError", "Photo", "QualityError", "UnsafeImageError", "analyze_photos", "decode_image",
           "shine_by_region"]
