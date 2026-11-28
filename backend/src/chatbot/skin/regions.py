"""478 điểm MediaPipe Face Landmarker -> các vùng da (trán, mũi, hai má, cằm), góc mặt, khung cắt mặt.

Mỗi vùng là BAO LỒI của một tập điểm FaceMesh (không phụ thuộc thứ tự điểm), sau đó TRỪ mắt / lông mày / môi để không
đếm nhầm mụn trên môi hay lông mày, và các vùng được cắt cho không chồng nhau (ưu tiên theo thứ tự `REGIONS`).
Toạ độ landmark chuẩn hoá [0, 1] theo ảnh đã xoay đúng chiều (trình duyệt vẽ ra canvas trước khi gửi).
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

N_LANDMARKS = 478

REGION_POINTS = {
    "forehead": [109, 10, 338, 297, 332, 284, 54, 103, 67, 70, 63, 105, 66, 107, 9, 336, 296, 334, 293, 300,
                 151, 108, 69, 104, 68, 337, 299, 333, 298],
    "nose": [168, 6, 197, 195, 5, 4, 1, 19, 94, 2, 98, 327, 48, 278, 64, 294, 129, 358, 49, 279, 102, 331,
             220, 440, 45, 275, 51, 281, 3, 248, 196, 419, 122, 351, 193, 417],
    "right_cheek": [116, 117, 118, 119, 100, 126, 142, 203, 206, 216, 207, 187, 147, 123, 50, 101, 36, 205,
                    213, 192, 214, 138, 135, 210, 177, 137, 227, 132, 58],           # má dưới + quai hàm (vùng chữ U)
    "left_cheek": [345, 346, 347, 348, 329, 355, 371, 423, 426, 436, 427, 411, 376, 352, 280, 330, 266, 425,
                   433, 416, 434, 367, 364, 430, 401, 366, 447, 361, 288],
    "chin": [18, 83, 313, 201, 421, 200, 199, 175, 152, 148, 176, 377, 400, 208, 428, 171, 396, 140, 369, 32, 262],
}
REGIONS = tuple(REGION_POINTS)
REGION_LABELS = {"forehead": "Trán", "nose": "Mũi", "right_cheek": "Má phải", "left_cheek": "Má trái", "chin": "Cằm"}
T_ZONE = ("forehead", "nose", "chin")
U_ZONE = ("right_cheek", "left_cheek")

EXCLUDE = [
    [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185],           # môi
    [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],                          # mắt phải
    [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],                       # mắt trái
    [46, 53, 52, 65, 55, 70, 63, 105, 66, 107],                                                             # mày phải
    [276, 283, 282, 295, 285, 300, 293, 334, 296, 336],                                                     # mày trái
]
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
             176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]


def validate_landmarks(landmarks) -> np.ndarray:
    """(478, 2) toạ độ x, y chuẩn hoá; sai số điểm hoặc ngoài [0, 1] (cho lệch nhẹ 5% ở mép) -> ValueError."""
    arr = np.asarray(landmarks, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] != N_LANDMARKS or arr.shape[1] < 2:
        raise ValueError(f"Cần đúng {N_LANDMARKS} điểm mặt (x, y[, z]).")
    xy = arr[:, :2]
    if not np.isfinite(xy).all() or xy.min() < -0.05 or xy.max() > 1.05:
        raise ValueError("Toạ độ điểm mặt phải nằm trong ảnh (0-1).")
    return np.clip(xy, 0.0, 1.0)


def cut_off(landmarks) -> bool:
    """Khuôn mặt bị khung hình cắt mất một phần: có điểm mốc nằm ngoài ảnh quá 5 %."""
    arr = np.asarray(landmarks, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] != N_LANDMARKS or arr.shape[1] < 2 or not np.isfinite(arr[:, :2]).all():
        return False
    return bool(arr[:, :2].min() < -0.05 or arr[:, :2].max() > 1.05)


def _hull(points: np.ndarray) -> np.ndarray:
    """Bao lồi (monotone chain) — trả các đỉnh theo chiều kim đồng hồ ngược."""
    pts = sorted(map(tuple, points))
    if len(pts) <= 2:
        return np.asarray(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.asarray(lower[:-1] + upper[:-1])


def _polygon_mask(poly: np.ndarray, width: int, height: int) -> np.ndarray:
    img = Image.new("L", (width, height), 0)
    ImageDraw.Draw(img).polygon([tuple(p) for p in poly], fill=1)
    return np.asarray(img, dtype=bool)


def region_polygons(xy: np.ndarray) -> dict[str, list[list[float]]]:
    """Đa giác (toạ độ chuẩn hoá) của từng vùng — frontend vẽ viền vùng lên ảnh bằng chính dữ liệu này."""
    return {name: np.round(_hull(xy[idx]), 4).tolist() for name, idx in REGION_POINTS.items()}


def region_masks(xy: np.ndarray, width: int, height: int) -> dict[str, np.ndarray]:
    """Mask bool (height, width) cho từng vùng, đã trừ mắt / mày / môi và không chồng nhau."""
    scale = np.array([width, height])
    excluded = np.zeros((height, width), dtype=bool)
    for idx in EXCLUDE:
        excluded |= _polygon_mask(_hull(xy[idx] * scale), width, height)
    taken = excluded.copy()
    masks = {}
    for name, idx in REGION_POINTS.items():
        m = _polygon_mask(_hull(xy[idx] * scale), width, height) & ~taken
        masks[name] = m
        taken |= m
    return masks


def region_of(x: float, y: float, masks: dict[str, np.ndarray]) -> str | None:
    """Vùng chứa điểm chuẩn hoá (x, y) — dùng gán tâm khung mụn vào vùng; ngoài mọi vùng -> None."""
    any_mask = next(iter(masks.values()))
    h, w = any_mask.shape
    px, py = int(x * w), int(y * h)
    if not (0 <= px < w and 0 <= py < h):
        return None
    for name, m in masks.items():
        if m[py, px]:
            return name
    return None


def head_pose(xy: np.ndarray) -> tuple[float, float]:
    """(yaw, pitch) ước lượng bằng độ ['] từ vị trí chóp mũi giữa hai mép mặt / giữa sống mũi và cằm.
    Đủ để nhắc "nhìn thẳng"; không phải phép đo 3D chính xác."""
    left, right, tip = xy[234], xy[454], xy[1]
    r = (tip[0] - left[0]) / max(right[0] - left[0], 1e-6)
    top, chin = xy[168], xy[152]
    v = (tip[1] - top[1]) / max(chin[1] - top[1], 1e-6)
    return float((r - 0.5) * 180), float((v - 0.38) * 180)


def face_box(xy: np.ndarray, width: int, height: int, pad: float = 0.08) -> tuple[int, int, int, int]:
    """Khung chữ nhật quanh viền mặt (pixel), nới `pad` mỗi phía và cắt trong ảnh."""
    oval = xy[FACE_OVAL] * [width, height]
    x1, y1 = oval.min(axis=0)
    x2, y2 = oval.max(axis=0)
    dx, dy = (x2 - x1) * pad, (y2 - y1) * pad
    return (max(int(x1 - dx), 0), max(int(y1 - dy), 0), min(int(x2 + dx), width), min(int(y2 + dy), height))


def face_outline(xy: np.ndarray) -> list[list[float]]:
    """Viền mặt (36 điểm) — lưu khi khách cho lưu ảnh, để lần soi sau hiện mờ giúp đặt đúng tư thế."""
    return np.round(xy[FACE_OVAL], 4).tolist()
