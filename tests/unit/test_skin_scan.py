"""Quét ba góc: quy tắc chất lượng cho khung hình nghiêng, ghép số nốt mụn giữa các khung, mức độ chung."""
import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from chatbot.skin import analysis as A
from chatbot.skin import models as M
from chatbot.skin.classify import finalize
from chatbot.skin.quality import measure_quality
from chatbot.skin.regions import head_pose, region_masks, validate_landmarks

RAW = json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text())
XY = validate_landmarks(RAW)
ZONES = {"T": {"label": "chưa rõ", "confidence": "thấp", "shine": 0.0, "basis": "ảnh"},
         "U": {"label": "chưa rõ", "confidence": "thấp", "shine": 0.0, "basis": "ảnh"}}
ANSWERS = {"oil": "none", "tight": "normal", "sensitive": "rarely"}


def turned(near: float = 1.15, far: float = 0.45, flip: bool = False) -> list[list[float]]:
    """Mặt chuẩn bị ép một bên (bên khuất hẹp lại) quanh chóp mũi — mô phỏng quay đầu: mặc định quay sang phải (yaw < 0),
    `flip`: quay sang trái (yaw > 0)."""
    pts = np.asarray(RAW, dtype=np.float64).copy()
    cx = pts[1, 0]
    left, right = (near, far) if flip else (far, near)
    dx = pts[:, 0] - cx
    pts[:, 0] = np.clip(cx + np.where(dx < 0, dx * left, dx * right), 0.01, 0.99)
    return pts.tolist()


def jpeg(size: int = 800, brightness: int = 160) -> bytes:
    img = Image.new("RGB", (size, size), (brightness, int(brightness * 0.82), int(brightness * 0.72)))
    d = ImageDraw.Draw(img)
    for i in range(0, size, 10):
        d.line([(i, 0), (i, size)], fill=(brightness - 45,) * 3)
        d.line([(0, i), (size, i)], fill=(brightness - 45,) * 3)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def test_photos_are_sorted_by_head_angle_and_never_refused_for_it():
    side = validate_landmarks(turned())
    assert 15 < abs(head_pose(side)[0]) < 60
    assert A._pose(validate_landmarks(RAW)) == "front" and A._pose(side) in ("left", "right")
    assert A._pose(validate_landmarks(turned(near=1.2, far=0.08))) in ("left", "right")      # quay mạnh nhưng còn thấy mũi
    over = np.asarray(turned(near=1.2, far=0.08))
    over[1, 0] = over[454, 0] + 0.6 * (over[454, 0] - over[234, 0])   # chóp mũi ra ngoài viền mặt: quay quá (thật ~50°+)
    assert A._pose(validate_landmarks(over.tolist())) is None        # -> phân tích như ảnh cận da
    dark = measure_quality(Image.open(io.BytesIO(jpeg(brightness=30))), side)
    assert "too_dark" in dark.issues and not dark.ok                 # độ sáng / độ nét chỉ được ghi lại


class _Detector:
    """Mỗi lần gọi trả số nốt theo kịch bản: [(vùng, số nốt), ...] cho từng khung hình theo thứ tự front, rồi các góc."""
    def __init__(self, script):
        self.script, self.calls = list(script), 0

    names = ["acne"]

    def detect(self, crop):
        plan, out = self.script[self.calls], []
        self.calls += 1
        masks = self.masks[self.calls - 1](crop.width, crop.height)
        for region, n in plan:
            ys, xs = np.nonzero(masks[region])
            for k in range(n):
                i = (k * 997) % len(xs)                            # các điểm rải trong vùng
                out.append((xs[i] - 3, ys[i] - 3, xs[i] + 3, ys[i] + 3, 0.9, 0))
        return out


def _local_masks(landmarks):
    """Mask vùng trên ẢNH CẮT mặt, tính như `analysis._acne_in_frame`."""
    from chatbot.skin.regions import face_box

    xy = validate_landmarks(landmarks)

    def build(w, h, size=800):
        x1, y1, x2, y2 = face_box(xy, size, size)
        local = np.clip((xy * [size, size] - [x1, y1]) / [x2 - x1, y2 - y1], 0, 1)
        return region_masks(local, w, h)
    return build


def _scan(monkeypatch, script, left=None, right=None):
    left, right = left or turned(flip=True), right or turned()
    det = _Detector(script)
    det.masks = [_local_masks(RAW), _local_masks(left), _local_masks(right)]
    monkeypatch.setattr(M, "get_detector", lambda: det)
    return A.analyze_photos([(jpeg(), RAW), (jpeg(), left), (jpeg(), right)])


def test_each_cheek_comes_from_the_view_that_shows_it_best_and_nothing_is_summed(monkeypatch):
    result = _scan(monkeypatch, [
        [("forehead", 4), ("right_cheek", 2), ("left_cheek", 1)],          # chính diện
        [("right_cheek", 3), ("left_cheek", 9), ("forehead", 1)],         # một góc nghiêng
        [("right_cheek", 7), ("left_cheek", 2)],                          # góc nghiêng kia
    ])
    frames = result["measures"]["acne_frames"]
    views = frames["cheek_view"]
    assert set(views.values()) == {"left", "right"} and views["right_cheek"] != views["left_cheek"]
    for cheek in ("right_cheek", "left_cheek"):                           # số nốt của má = số nốt ở khung thấy má đó rõ nhất
        assert result["acne_by_region"][cheek] == frames["by_region"][views[cheek]][cheek]
    assert result["acne_by_region"]["forehead"] == 4                      # trán vẫn lấy từ ảnh chính diện
    assert frames["totals"] == {"front": 7, "left": 13, "right": 9}
    assert set(result["measures"]["sides"]) == {"left", "right"}
    assert all(d["region"] for d in result["measures"]["sides"]["left"]["detections"])


class _NoAcne:
    names = ["acne"]

    def detect(self, img):
        return []


def test_a_second_photo_of_the_same_angle_is_kept_as_a_close_up(monkeypatch):
    monkeypatch.setattr(M, "get_detector", lambda: _NoAcne())
    result = A.analyze_photos([(jpeg(), turned()), (jpeg(), turned())])
    assert result["names"] == ["right", "close-1"] and len(result["measures"]["closeups"]) == 1


def test_side_photos_alone_are_enough_without_a_front_photo(monkeypatch):
    det = _Detector([[("right_cheek", 3), ("left_cheek", 1)], [("left_cheek", 5)]])
    det.masks = [_local_masks(turned()), _local_masks(turned(flip=True))]
    monkeypatch.setattr(M, "get_detector", lambda: det)
    result = A.analyze_photos([(jpeg(), turned()), (jpeg(), turned(flip=True))])
    assert sorted(result["names"]) == ["left", "right"] and result["regions"] == {} and result["outline"] is None
    assert result["acne_by_region"]["left_cheek"] == 5 and result["acne_by_region"]["right_cheek"] == 3   # mỗi vùng: góc thấy nhiều nhất
    assert "redness" not in result["measures"] and result["zones"]["T"]["label"] == "chưa rõ"         # chưa có ảnh thẳng


def test_a_face_tilted_beyond_the_region_limits_is_analysed_as_a_close_up(monkeypatch):
    """Ảnh selfie cúi / ngửa nhiều: không từ chối "hãy nhìn thẳng", mà tìm mụn trên cả ảnh như ảnh cận da."""
    monkeypatch.setattr(M, "get_detector", lambda: _NoAcne())
    tilted = np.asarray(RAW, dtype=np.float64).copy()
    top, chin = tilted[168, 1], tilted[152, 1]
    tilted[1, 1] = top + (chin - top) * 0.62                     # pitch ~ (0,62 - 0,38) x 180 = 43 > MAX_PITCH
    result = A.analyze_photos([(jpeg(), tilted.tolist())])
    assert result["names"] == ["close-1"] and result["regions"] == {} and len(result["measures"]["closeups"]) == 1


def test_a_face_cut_off_by_the_frame_is_analysed_as_a_close_up(monkeypatch):
    """MediaPipe vẫn trả điểm mốc khi một phần khuôn mặt nằm ngoài ảnh; ảnh đó được phân tích như ảnh cận da, không báo lỗi."""
    monkeypatch.setattr(M, "get_detector", lambda: _NoAcne())
    cut = np.asarray(RAW, dtype=np.float64).copy()
    cut[:, 1] -= 0.35                                            # trán nằm ngoài mép trên của ảnh
    result = A.analyze_photos([(jpeg(), cut.tolist())])
    assert result["names"] == ["close-1"] and result["regions"] == {}


def test_skin_under_a_yellow_green_cast_passes_the_skin_gate_and_packaging_does_not():
    from chatbot.skin.quality import QualityError, measure_closeup

    assert measure_closeup(Image.new("RGB", (600, 600), (154, 153, 122))).face_ratio > 0.9      # da dưới ánh sáng ngả vàng-xanh
    blue = Image.new("RGB", (600, 600), (40, 90, 200))
    with pytest.raises(QualityError):
        measure_closeup(blue)                                                                    # bao bì xanh dương
    blue.paste((198, 150, 128), (0, 0, 270, 270))
    with pytest.raises(QualityError):
        measure_closeup(blue)                                                                    # da chỉ chiếm 20 % ảnh


class _Scars:
    names = ["atrophic_scar"]

    def detect(self, img):
        return [(40 + 60 * i, 100, 70 + 60 * i, 130, score, 0) for i, score in enumerate((0.6, 0.5, 0.45, 0.4, 0.35, 0.2, 0.12))]


def test_only_confident_scars_count_towards_the_scar_advice(monkeypatch):
    monkeypatch.setattr(M, "get_detector", lambda: _Scars())
    monkeypatch.setattr(A, "skin_area", lambda img: None)          # ảnh giả không phải mặt: chỉ xét luật sẹo
    measures = A.analyze_photos([(jpeg(), None)])["measures"]
    assert measures["lesions"]["close-1"] == {"atrophic_scar": 6} and measures["sure_scars"] == 5   # khung 0,12 dưới SCAR_MIN


def test_overall_level_takes_the_photo_with_most_spots_face_or_close_up():
    """Ảnh cận chỉ thấy một mảng da nên số nốt là cận dưới; mức chung theo ảnh (mặt hay cận) thấy nhiều nốt nhất."""
    from chatbot.skin.classify import overall_acne_level
    assert overall_acne_level({}, {"closeups": [{"count": 27}]}) == "vừa"
    assert overall_acne_level({"chin": 1}, {"closeups": [{"count": 1}]}) == "không thấy rõ"
    assert overall_acne_level({"chin": 20}, {"closeups": [{"count": 3}]}) == "vừa"


def test_overall_level_uses_the_frame_with_most_spots_not_the_sum():
    by_region = {"forehead": 4, "right_cheek": 9, "left_cheek": 9}                       # tổng các vùng đã ghép = 22
    single = finalize(ZONES, ANSWERS, by_region)
    assert single["acne_total"] == 22
    scan = finalize(ZONES, ANSWERS, by_region, {"acne_frames": {"totals": {"front": 7, "left": 12, "right": 11}}})
    assert scan["acne_total"] == 12 and next(c for c in scan["concerns"] if c["id"] == "acne")["level"] == "nhẹ"
    assert "Da mụn" not in scan["skin_types"]                                            # 12 nốt ở khung nhiều nhất: chưa tới mức "vừa"


def test_acne_overview_is_the_single_source_of_levels_for_the_screens():
    from chatbot.skin.classify import acne_overview

    assert acne_overview({"left_cheek": 1}) == {"level": "không thấy rõ", "regions": {}, "closeups": []}   # 1 nốt: không nêu vùng nào
    few = acne_overview({"chin": 3, "forehead": 1})
    assert few == {"level": "nhẹ", "regions": {"chin": "ít"}, "closeups": []}                                       # vùng dưới 2 nốt không được nêu
    scan = acne_overview({"chin": 6, "left_cheek": 20}, {"acne_frames": {"totals": {"front": 9, "left": 14, "right": 30}}})
    assert scan["level"] == "vừa" and scan["regions"] == {"chin": "vừa", "left_cheek": "nhiều"}    # mức chung theo khung nhiều nốt nhất
