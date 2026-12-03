"""Số đo bổ sung của Phân tích da: độ đỏ (đo màu) và hình học căn mặt / chia vùng của phần nếp nhăn — không cần model."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from chatbot.skin.classify import finalize
from chatbot.skin.redness import CHEEK_CUTS, NOSE_CUTS, a_star, redness_by_region, redness_levels
from chatbot.skin.regions import region_masks, validate_landmarks
from chatbot.skin.routine import TARGETS
from chatbot.skin.wrinkles import ZONES, align, anchors_from_mesh, densities, ffhq_quad, zone_masks

XY = validate_landmarks(json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text()))
SKIN = (196, 160, 140)
ZONES_T = {"T": {"label": "chưa rõ", "confidence": "thấp", "shine": 0.0, "basis": "ảnh"},
           "U": {"label": "chưa rõ", "confidence": "thấp", "shine": 0.0, "basis": "ảnh"}}
ANSWERS = {"oil": "none", "tight": "normal", "sensitive": "rarely"}


# Độ đỏ
def test_a_star_is_zero_for_grey_and_positive_for_red():
    px = np.array([[[128, 128, 128], [200, 80, 80], [80, 200, 80]]], dtype=np.uint8)
    grey, red, green = a_star(px)[0]
    assert abs(grey) < 0.5 and red > 30 and green < -30


def _face(size=512, patch=None, tint=(0, 0, 0)):
    """Mặt màu da đều; `patch` = tên vùng được tô đỏ; `tint` = ánh sáng ngả màu phủ đều cả ảnh."""
    masks = region_masks(XY, size, size)
    a = np.empty((size, size, 3), dtype=np.int16)
    a[:] = SKIN
    if patch:
        a[masks[patch]] = (215, 120, 115)
    a += np.array(tint, dtype=np.int16)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), masks


def test_red_patch_is_found_only_where_it_is():
    img, masks = _face(patch="left_cheek")
    r = redness_by_region(img, masks)
    assert r["left_cheek"] > 0.9 and r["right_cheek"] == 0 and r["nose"] == 0 and r["forehead"] == 0
    assert redness_levels(r) == {"cheeks": "nhiều", "nose": "không thấy rõ"}


def test_even_skin_and_a_uniform_colour_cast_are_not_redness():
    for tint in ((0, 0, 0), (30, 0, -10), (25, 10, 0)):                 # đèn vàng / đèn ngả đỏ phủ đều cả mặt
        img, masks = _face(tint=tint)
        r = redness_by_region(img, masks)
        assert max(r.values()) == 0, (tint, r)
        assert set(redness_levels(r).values()) == {"không thấy rõ"}


def test_redness_levels_follow_the_population_cut_offs():
    assert redness_levels({"right_cheek": CHEEK_CUTS[0] - 0.01, "nose": NOSE_CUTS[0] - 0.01}) == {"cheeks": "không thấy rõ",
                                                                                              "nose": "không thấy rõ"}
    assert redness_levels({"left_cheek": CHEEK_CUTS[0], "nose": NOSE_CUTS[1]}) == {"cheeks": "vừa", "nose": "nhiều"}
    assert redness_levels({}) == {"cheeks": "không thấy rõ", "nose": "không thấy rõ"}


def test_redness_becomes_a_concern_with_soothing_actives():
    calm = finalize(ZONES_T, ANSWERS, {}, {"redness": {"right_cheek": 0.05, "nose": 0.1}})
    assert not any(c["id"] == "redness" for c in calm["concerns"]) and "đỏ" not in calm["summary"]
    red = finalize(ZONES_T, ANSWERS, {}, {"redness": {"right_cheek": 0.4, "left_cheek": 0.1, "nose": 0.3}})
    concern = next(c for c in red["concerns"] if c["id"] == "redness")
    assert concern["level"] == "nhiều" and concern["where"] == ["hai má", "mũi"] and "phụ thuộc ánh sáng" in concern["basis"]
    assert "hai má và mũi" in red["summary"]
    assert "Centella Asiatica" in TARGETS["redness"]["actives"] and "Làm dịu da" in TARGETS["redness"]["benefits"]
    assert finalize(ZONES_T, ANSWERS, {})["concerns"] == finalize(ZONES_T, ANSWERS, {}, None)["concerns"]   # hồ sơ cũ không có số đo


# Căn mặt và chia vùng cho nếp nhăn
FFHQ_POINTS = np.array([[384.0, 480.0], [640.0, 480.0], [512.0, 705.0]])      # mắt trái, mắt phải, miệng của một ảnh FFHQ điển hình


def test_ffhq_quad_of_an_already_aligned_face_is_the_whole_image():
    quad = ffhq_quad(*FFHQ_POINTS)
    assert np.allclose(quad, [[0, 0], [0, 1024], [1024, 1024], [1024, 0]], atol=12)


def test_align_brings_a_shifted_scaled_rotated_face_back_to_ffhq_framing():
    base = Image.new("RGB", (1024, 1024), SKIN)
    angle, scale, shift = np.deg2rad(12), 0.55, np.array([420.0, 260.0])
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    moved = (FFHQ_POINTS - 512) @ rot.T * scale + 512 * scale + shift          # cùng khuôn mặt trong một ảnh selfie 1600 px
    aligned, pts = align(base.resize((1600, 1600)), *moved)
    assert aligned.size == (1024, 1024)
    assert np.abs(pts - FFHQ_POINTS).max() < 15                                 # mắt / miệng về đúng vị trí chuẩn
    assert abs(np.hypot(*(pts[1] - pts[0])) - 256) < 4                          # hai mắt cách nhau ~256 px như FFHQ


def test_anchors_from_mesh_orders_eyes_left_to_right_in_the_image():
    left, right, mouth = anchors_from_mesh(XY, 1000, 1000)
    assert left[0] < right[0] and mouth[1] > left[1] and abs(left[1] - right[1]) < 40
    flipped = XY.copy()
    flipped[:, 0] = 1 - flipped[:, 0]                                           # ảnh soi gương vẫn phải cho trái < phải
    fl, fr, _ = anchors_from_mesh(flipped, 1000, 1000)
    assert fl[0] < fr[0]


def test_zone_masks_split_forehead_eyes_mouth_without_overlap():
    masks = zone_masks(FFHQ_POINTS)
    assert set(masks) == set(ZONES)
    assert masks["forehead"][250, 512] and masks["eyes"][520, 300] and masks["mouth"][760, 512]
    assert not (masks["forehead"] & masks["eyes"]).any() and not (masks["eyes"] & masks["mouth"]).any()
    assert not masks["forehead"][250, 60] and not masks["mouth"][1022, 512]     # ngoài khuôn mặt


def test_densities_count_wrinkle_pixels_per_zone():
    wrinkle = np.zeros((1024, 1024), dtype=bool)
    wrinkle[240:246, 380:640] = True                                            # một nếp ngang trán
    d = densities(wrinkle, FFHQ_POINTS)
    assert d["forehead"] > 0.005 and d["eyes"] == 0 and d["mouth"] == 0


# Mức nếp nhăn và vấn đề "Nếp nhăn"
def test_wrinkle_levels_follow_the_calibrated_cut_offs_per_zone():
    from chatbot.skin.wrinkles import ZONE_CUTS, wrinkle_levels

    low = {z: ZONE_CUTS[z][0] * 0.5 for z in ZONES}
    mid = {z: (ZONE_CUTS[z][0] + ZONE_CUTS[z][1]) / 2 for z in ZONES}
    high = {z: ZONE_CUTS[z][1] * 1.5 for z in ZONES}
    assert set(wrinkle_levels(low).values()) == {"ít"} and set(wrinkle_levels(mid).values()) == {"vừa"}
    assert set(wrinkle_levels(high).values()) == {"nhiều"}
    assert wrinkle_levels({"forehead": 0.0}) == {"forehead": "ít"} and wrinkle_levels({}) == {}


def test_wrinkles_become_a_concern_only_when_two_zones_are_in_the_top_group():
    from chatbot.skin.wrinkles import ZONE_CUTS

    def density(**levels):
        pick = {"ít": lambda c: c[0] * 0.5, "vừa": lambda c: (c[0] + c[1]) / 2, "nhiều": lambda c: c[1] * 1.5}
        return {"wrinkles": {"density": {z: pick[lv](ZONE_CUTS[z]) for z, lv in levels.items()}}}

    for calm in (density(forehead="ít", eyes="vừa", mouth="vừa"), density(forehead="ít", eyes="nhiều", mouth="vừa")):
        result = finalize(ZONES_T, ANSWERS, {}, calm)                                # một vùng "nhiều" chưa đủ để nêu
        assert not any(c["id"] == "wrinkle" for c in result["concerns"]) and "nếp nhăn" not in result["summary"]
    two = finalize(ZONES_T, ANSWERS, {}, density(forehead="nhiều", eyes="nhiều", mouth="ít"))
    concern = next(c for c in two["concerns"] if c["id"] == "wrinkle")
    assert concern["level"] == "vừa" and concern["where"] == ["trán", "quanh mắt"] and "cười" in concern["basis"]
    assert "trán, quanh mắt" in two["summary"]
    three = finalize(ZONES_T, ANSWERS, {}, density(forehead="nhiều", eyes="nhiều", mouth="nhiều"))
    assert next(c for c in three["concerns"] if c["id"] == "wrinkle")["level"] == "nhiều"
    assert "Retinol" in TARGETS["wrinkle"]["actives"] and TARGETS["wrinkle"]["benefits"] == ["Chống lão hoá"]


def test_wrinkle_lines_follow_each_wrinkle_inside_the_zones_and_map_back_to_the_photo():
    from chatbot.skin.wrinkles import wrinkle_lines

    mask = np.zeros((1024, 1024), dtype=bool)
    mask[240:244, 400:600] = True                              # nếp ngang trán: được vẽ
    mask[1000:1004, 60:160] = True                             # ngoài ba vùng đo: bỏ
    mask[300:304, 700:708] = True                              # quá ngắn: bỏ
    identity = np.array([[0, 0], [0, 1024], [1024, 1024], [1024, 0]], dtype=float)
    lines = wrinkle_lines(mask, FFHQ_POINTS, identity, (1024, 1024))
    assert len(lines) == 1
    xs, ys = [p[0] for p in lines[0]], [p[1] for p in lines[0]]
    assert 0.38 < min(xs) and max(xs) < 0.6 and all(0.23 < y < 0.24 for y in ys)

    # ảnh gốc gấp đôi, khung FFHQ nằm ở góc trên-trái: toạ độ chuẩn hoá theo ảnh gốc
    lines = wrinkle_lines(mask, FFHQ_POINTS, identity, (2048, 2048))
    assert all(x < 0.3 and y < 0.12 for x, y in lines[0])
    assert wrinkle_lines(np.zeros((1024, 1024), dtype=bool), FFHQ_POINTS, identity, (1024, 1024)) == []
