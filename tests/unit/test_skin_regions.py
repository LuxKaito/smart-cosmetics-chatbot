"""Chia vùng da từ 478 điểm MediaPipe + kiểm chất lượng ảnh — dùng mặt chuẩn (canonical face) của MediaPipe, không cần model."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from chatbot.skin.quality import laplacian_variance, measure_quality
from chatbot.skin.regions import REGIONS, T_ZONE, U_ZONE, face_box, head_pose, region_masks, region_of, validate_landmarks

LANDMARKS = json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text())


def test_validate_landmarks_shape_and_range():
    pts = validate_landmarks(LANDMARKS)
    assert pts.shape == (478, 2)
    with pytest.raises(ValueError):
        validate_landmarks(LANDMARKS[:100])
    with pytest.raises(ValueError):
        validate_landmarks([[2.0, 0.5, 0.0]] * 478)


def test_regions_cover_skin_and_avoid_eyes_and_lips():
    masks = region_masks(validate_landmarks(LANDMARKS), 400, 400)
    assert set(masks) == set(REGIONS) and set(T_ZONE) | set(U_ZONE) == set(REGIONS)
    for name, m in masks.items():
        assert m.sum() > 200, name                                   # mỗi vùng có diện tích thật
    union = sum(m.astype(int) for m in masks.values())
    assert union.max() == 1                                          # các vùng không chồng nhau
    pts = validate_landmarks(LANDMARKS) * 400
    for idx in (13, 14, 468, 473):                                   # giữa môi, tâm mống mắt
        x, y = pts[idx].astype(int)
        assert union[y, x] == 0
    assert region_of(0.0, 0.0, masks) is None
    x, y = pts[151] / 400                                            # giữa trán
    assert region_of(x, y, masks) == "forehead"


def test_head_pose_is_frontal_for_the_canonical_face_and_detects_turning():
    yaw, pitch = head_pose(validate_landmarks(LANDMARKS))
    assert abs(yaw) < 5 and abs(pitch) < 12
    turned = validate_landmarks(LANDMARKS).copy()
    turned[1, 0] += 0.08                                             # chóp mũi lệch hẳn sang một bên
    assert abs(head_pose(turned)[0]) > 15


def _face_image(blur=0, brightness=150, size=600):
    img = Image.new("RGB", (size, size), (brightness, int(brightness * 0.85), int(brightness * 0.75)))
    d = ImageDraw.Draw(img)
    for i in range(0, size, 12):                                     # kết cấu chi tiết (lỗ chân lông giả)
        d.line([(i, 0), (i, size)], fill=(brightness - 40,) * 3, width=1)
        d.line([(0, i), (size, i)], fill=(brightness - 40,) * 3, width=1)
    return img.filter(ImageFilter.GaussianBlur(blur)) if blur else img


def test_laplacian_drops_when_blurred():
    sharp = laplacian_variance(np.asarray(_face_image().convert("L"), dtype=np.float32))
    blurred = laplacian_variance(np.asarray(_face_image(blur=4).convert("L"), dtype=np.float32))
    assert sharp > 5 * blurred


def test_measure_quality_names_each_problem_without_refusing_the_photo():
    """Ảnh tối / mờ / mặt xa / ảnh nhỏ vẫn được phân tích: chỉ ghi lại vấn đề để báo khách AI có thể bỏ sót."""
    pts = validate_landmarks(LANDMARKS)
    report = measure_quality(_face_image(), pts)
    assert report.ok and report.issues == [] and report.face_ratio > 0.35
    assert "too_dark" in measure_quality(_face_image(brightness=35), pts).issues
    assert "blurry" in measure_quality(_face_image(blur=6), pts).issues
    small = pts * 0.3 + 0.35                                          # mặt chỉ chiếm ~18% khung
    assert "face_too_small" in measure_quality(_face_image(), small).issues
    assert "low_resolution" in measure_quality(_face_image(size=300), pts).issues


def test_face_box_pads_and_clips():
    x1, y1, x2, y2 = face_box(validate_landmarks(LANDMARKS), 1000, 1000, pad=0.1)
    assert 0 <= x1 < x2 <= 1000 and 0 <= y1 < y2 <= 1000 and (x2 - x1) > 600
