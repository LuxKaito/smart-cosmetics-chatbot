"""Đo chất lượng ảnh (phía server — trình duyệt đã xếp loại sơ bộ): cỡ ảnh, cỡ mặt, độ sáng, độ nét.

Hai loại ảnh: ảnh có khuôn mặt (có 478 điểm mốc: thẳng hoặc nghiêng) đo trên mặt đã resize về bề rộng cố định; ảnh cận da
(không thấy đủ khuôn mặt) đo trên vùng da tìm bằng màu da. Ảnh có vấn đề VẪN được phân tích (`issues` để ghi chú cho khách);
chỉ ảnh không thấy da mới bị từ chối.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from chatbot.skin.regions import face_box, head_pose, region_masks

MIN_SIDE = 480                  # cạnh ngắn của ảnh (px)
MIN_FACE_RATIO = 0.35           # bề rộng mặt / bề rộng ảnh
BRIGHTNESS = (70, 210)          # độ sáng trung bình vùng da (0-255)
MIN_SHARPNESS = 25.0            # phương sai Laplacian trên mặt đã resize về 512 px
MAX_YAW, MAX_PITCH = 18.0, 20.0
# Góc `yaw` của head_pose KHÔNG phải độ thật: đo trên mô hình mặt 3D chuẩn của MediaPipe, quay thật 10° -> ~20, 20° -> ~42,
# 30° -> ~67, 45° -> ~116. Ảnh nghiêng nhận từ quay thật ~7° tới ~48° (người dùng chỉ cần "quay sang trái / phải").
SIDE_MAX_YAW = 130.0
SIDE_MAX_PITCH = 25.0
MIN_FACE_HEIGHT_RATIO = 0.47    # mặt nghiêng hẹp lại nên đo CHIỀU CAO mặt / bề rộng ảnh (0,35 bề rộng x tỉ lệ cao / rộng ~1,35)
ANALYSIS_WIDTH = 512
# Ảnh cận da: tỉ lệ điểm ảnh màu da (`skin_mask`) và mảng da liền lớn nhất trên ảnh thu về 256 px. Ngưỡng chọn để ảnh sản phẩm
# ít lọt qua còn ảnh da thật qua 99–100 %.
MIN_SKIN_RATIO, MIN_SKIN_BLOB = 0.25, 0.15

# Chỉ một trường hợp bị TỪ CHỐI: ảnh không thấy da. Mọi vấn đề khác của ảnh (tối, chói, mờ, mặt xa, ảnh nhỏ) vẫn phân tích,
# chỉ ghi chú cho khách là AI có thể bỏ sót (xem ISSUE_LABELS).
NOT_SKIN_MESSAGE = ("Ảnh này chưa thấy vùng da nào nên mình chưa phân tích được. Bạn gửi giúp mình ảnh chụp gần da mặt (thẳng, "
                    "nghiêng hoặc cận vùng có mụn), mặt mộc và đủ sáng nhé.")
ISSUE_LABELS = {
    "low_resolution": "nhỏ",
    "face_too_small": "chụp mặt ở xa",
    "too_dark": "hơi tối",
    "too_bright": "bị chói",
    "blurry": "hơi mờ",
}


class QualityError(Exception):
    """Ảnh không thấy da — lỗi duy nhất làm dừng phân tích."""
    code = "not_skin"
    message = NOT_SKIN_MESSAGE

    def __init__(self):
        super().__init__(NOT_SKIN_MESSAGE)


@dataclass
class QualityReport:
    ok: bool
    width: int
    height: int
    face_ratio: float
    brightness: float
    sharpness: float
    yaw: float
    pitch: float
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {k: round(v, 3) if isinstance(v, float) else v for k, v in asdict(self).items()}


def laplacian_variance(gray: np.ndarray) -> float:
    """Phương sai của toán tử Laplace 4 lân cận — thấp nghĩa là ảnh mờ."""
    lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:])
    return float(lap.var())


def face_crop(img: Image.Image, xy: np.ndarray, width: int = ANALYSIS_WIDTH) -> tuple[Image.Image, np.ndarray]:
    """(ảnh mặt đã cắt + resize về `width`, landmark đổi sang toạ độ chuẩn hoá của ảnh cắt)."""
    W, H = img.size
    x1, y1, x2, y2 = face_box(xy, W, H)
    crop = img.crop((x1, y1, x2, y2))
    scale = width / max(crop.width, 1)
    crop = crop.resize((width, max(int(crop.height * scale), 1)), Image.BILINEAR)
    local = (xy * [W, H] - [x1, y1]) / [x2 - x1, y2 - y1]
    return crop, np.clip(local, 0, 1)


def skin_mask(img: Image.Image) -> np.ndarray:
    """Điểm ảnh có màu da (hộp YCrCb theo Chai & Ngan 1999), đã bỏ chấm lẻ. Biên dưới của Cr là 130 để nhận cả da dưới ánh
    sáng ngả vàng / xanh (phòng có rèm, tường màu)."""
    ycc = np.asarray(img.convert("YCbCr"), dtype=np.float32)
    y, cb, cr = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    mask = (cr >= 130) & (cr <= 175) & (cb >= 80) & (cb <= 125) & (y >= 40) & (y <= 245)
    return ndi.binary_opening(mask, iterations=1)


def skin_coverage(img: Image.Image) -> tuple[float, float]:
    """(tỉ lệ da, tỉ lệ mảng da liền lớn nhất) trên ảnh thu nhỏ còn 256 px."""
    small = img.convert("RGB")
    small.thumbnail((256, 256))
    mask = skin_mask(small)
    labels, n = ndi.label(mask)
    biggest = float(np.bincount(labels.ravel())[1:].max() / mask.size) if n else 0.0
    return float(mask.mean()), biggest


def measure_closeup(img: Image.Image) -> QualityReport:
    """Ảnh cận da (không có điểm mốc khuôn mặt). Ném `QualityError` khi không thấy rõ một mảng da; `face_ratio` = tỉ lệ da."""
    W, H = img.size
    ratio, biggest = skin_coverage(img)
    if ratio < MIN_SKIN_RATIO or biggest < MIN_SKIN_BLOB:
        raise QualityError()
    small = img.convert("RGB").resize((ANALYSIS_WIDTH, max(1, round(H * ANALYSIS_WIDTH / W))), Image.BILINEAR)
    skin = skin_mask(small)
    gray = np.asarray(small.convert("L"), dtype=np.float32)
    brightness = float(gray[skin].mean())
    sharpness = laplacian_variance(np.where(ndi.binary_erosion(skin, iterations=3), gray, gray[skin].mean()))
    issues = _issues(min(W, H), True, brightness, sharpness)
    return QualityReport(not issues, W, H, round(ratio, 3), brightness, sharpness, 0.0, 0.0, issues)


def measure_quality(img: Image.Image, xy: np.ndarray) -> QualityReport:
    """Ảnh có khuôn mặt (thẳng hoặc nghiêng): cỡ mặt, độ sáng và độ nét đo trên vùng mặt."""
    W, H = img.size
    oval_w = (xy[454, 0] - xy[234, 0])
    yaw, pitch = head_pose(xy)
    if abs(yaw) <= MAX_YAW:
        big_enough = oval_w >= MIN_FACE_RATIO
    else:                                         # mặt nghiêng hẹp lại: đo chiều cao mặt so với bề rộng ảnh
        big_enough = (xy[152, 1] - xy[10, 1]) * H >= MIN_FACE_HEIGHT_RATIO * W
    crop, local = face_crop(img, xy)
    masks = region_masks(local, crop.width, crop.height)
    skin = np.zeros((crop.height, crop.width), dtype=bool)
    for m in masks.values():
        skin |= m
    gray = np.asarray(crop.convert("L"), dtype=np.float32)
    brightness = float(gray[skin].mean()) if skin.any() else float(gray.mean())
    sharpness = laplacian_variance(gray)
    issues = _issues(min(W, H), big_enough, brightness, sharpness)
    return QualityReport(not issues, W, H, round(float(oval_w), 3), brightness, sharpness, yaw, pitch, issues)


def _issues(short_side: int, big_enough: bool, brightness: float, sharpness: float) -> list[str]:
    issues = []
    if short_side < MIN_SIDE:
        issues.append("low_resolution")
    if not big_enough:
        issues.append("face_too_small")
    if brightness < BRIGHTNESS[0]:
        issues.append("too_dark")
    elif brightness > BRIGHTNESS[1]:
        issues.append("too_bright")
    if sharpness < MIN_SHARPNESS:
        issues.append("blurry")
    return issues
