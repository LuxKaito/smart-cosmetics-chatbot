"""Giải mã YOLO, chỉ số bóng dầu, quy tắc loại da / câu hỏi / mức độ — không cần model thật."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from chatbot.skin.analysis import shine_by_region
from chatbot.skin.classify import (
    QUESTIONS,
    acne_level,
    finalize,
    infer_zones,
    questions_needed,
    region_level,
)
from chatbot.skin.models import decode_yolo, nms
from chatbot.skin.regions import region_masks, validate_landmarks

XY = validate_landmarks(json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text()))


# YOLO
def _raw(boxes):
    """Đầu ra giả (5, 8400): mỗi khung (cx, cy, w, h, score) theo toạ độ ảnh letterbox 640."""
    out = np.zeros((5, 8400), dtype=np.float32)
    for i, b in enumerate(boxes):
        out[:, i] = b
    return out


def test_decode_yolo_thresholds_nms_and_unletterboxes():
    out = _raw([(320, 320, 40, 40, 0.9), (322, 321, 40, 40, 0.8),     # trùng nhau -> giữ 1
                (100, 100, 20, 20, 0.5), (500, 500, 20, 20, 0.1)])    # dưới ngưỡng -> bỏ
    # ảnh gốc 1280x640 -> scale 0.5, pad dọc 160
    dets = decode_yolo(out, conf=0.3, iou=0.45, scale=0.5, pad=(0, 160))
    assert len(dets) == 2
    (x1, y1, x2, y2, s, cls) = dets[0]
    assert cls == 0
    assert s == np.float32(0.9) and (x1, y1, x2, y2) == (600, 280, 680, 360)


def test_nms_keeps_best_of_overlapping():
    boxes = np.array([[0, 0, 10, 10], [1, 1, 11, 11], [50, 50, 60, 60]], dtype=float)
    assert nms(boxes, np.array([0.5, 0.9, 0.7])) == [1, 2]


# Bóng dầu
def test_shine_is_absolute_and_located():
    W = H = 512
    img = Image.new("RGB", (W, H), (190, 150, 130))                    # da bình thường, không lóa
    masks = region_masks(XY, W, H)
    flat = shine_by_region(img, masks)
    assert all(v == 0 for v in flat.values())
    d = ImageDraw.Draw(img)
    ys, xs = np.nonzero(masks["forehead"])
    for x, y in list(zip(xs, ys, strict=True))[::9]:                                 # đốm lóa trắng rải trên trán
        d.point((int(x), int(y)), fill=(252, 250, 248))
    shiny = shine_by_region(img, masks)
    assert shiny["forehead"] > 0.08 and shiny["right_cheek"] == 0


# Suy luận vùng + câu hỏi
def test_infer_zones_never_claims_high_confidence_from_image_alone():
    strong = infer_zones({"forehead": 0.09, "nose": 0.08, "chin": 0.05, "right_cheek": 0.01, "left_cheek": 0.01})
    assert strong["T"]["label"] == "dầu" and strong["T"]["confidence"] == "trung bình"
    weak = infer_zones({"forehead": 0.03, "nose": 0.03, "chin": 0.02, "right_cheek": 0.0, "left_cheek": 0.0})
    assert weak["T"]["confidence"] == "thấp"
    assert weak["U"]["label"] == "chưa rõ"                              # độ khô không đo được từ ảnh


def test_questions_needed():
    strong = infer_zones({"forehead": 0.09, "nose": 0.08, "chin": 0.05, "right_cheek": 0.0, "left_cheek": 0.0})
    assert questions_needed(strong) == ["oil", "tight", "sensitive"]   # ngưỡng chưa hiệu chỉnh -> vẫn hỏi dầu
    weak = infer_zones({"forehead": 0.0, "nose": 0.0, "chin": 0.0, "right_cheek": 0.0, "left_cheek": 0.0})
    assert questions_needed(weak) == ["oil", "tight", "sensitive"]
    assert set(QUESTIONS) == {"oil", "tight", "sensitive"}


def test_ministry_of_health_scale_uses_each_lesion_type():
    """QĐ 75/QĐ-BYT: chạm BẤT KỲ điều kiện nào là đủ. Ít nốt nhưng > 5 nang / cục vẫn là nặng."""
    from chatbot.skin.classify import byt_level
    assert byt_level({"closed_comedo": 10, "papule": 5}) == "nhẹ"
    assert byt_level({"papule": 10, "pustule": 5}) == "vừa"                       # 15 tổn thương viêm
    assert byt_level({"open_comedo": 12, "closed_comedo": 8}) == "vừa"              # 20 nhân mụn
    assert byt_level({"closed_comedo": 15, "papule": 10, "nodule": 5}) == "vừa"     # tổng 30
    assert byt_level({"papule": 3, "nodule": 6}) == "nặng"                          # 9 tổn thương nhưng 6 nang / cục
    assert byt_level({"papule": 40, "pustule": 11}) == "nặng"                       # > 50 tổn thương viêm
    assert byt_level({"atrophic_scar": 40, "papule": 1}) == "không thấy rõ"         # sẹo không tính vào mức độ trứng cá


def test_finalize_reports_lesion_groups_scars_and_doctor_advice_for_nodules():
    measures = {"lesions": {"front": {"closed_comedo": 4, "papule": 3, "nodule": 1, "atrophic_scar": 7},
                            "close-1": {"papule": 6}}}
    r = finalize(_zones(), {"oil": "none", "tight": "normal", "sensitive": "rarely"}, {"chin": 8}, measures)
    assert r["lesions"] == {"non_inflammatory": 4, "inflammatory": 6, "nodular": 1, "scars": 7}   # mỗi loại: ảnh thấy nhiều nhất
    assert r["acne_level"] == "nhẹ" and r["see_doctor"] is True                                  # có nang / cục -> khám bác sĩ
    assert next(c for c in r["concerns"] if c["id"] == "scar")["level"] == "7 vết"
    assert "QĐ 75/QĐ-BYT" in r["summary"] and "1 nang / cục" in r["summary"]


def test_scar_advice_needs_several_confident_scars_and_stored_results_without_the_count_have_none():
    answers = {"oil": "none", "tight": "normal", "sensitive": "rarely"}
    lesions = {"close-1": {"closed_comedo": 6, "atrophic_scar": 9}}
    few = finalize(_zones(), answers, {}, {"lesions": lesions, "closeups": [{"count": 6}], "sure_scars": 4})
    many = finalize(_zones(), answers, {}, {"lesions": lesions, "closeups": [{"count": 6}], "sure_scars": 5})
    stored = finalize(_zones(), answers, {}, {"lesions": lesions, "closeups": [{"count": 6}]})
    assert many["scar_care"] and not few["scar_care"] and not stored["scar_care"]
    assert not many["see_doctor"]                                                   # sẹo không đổi mức mụn hay lời khuyên về mụn
    assert "sẹo lõm hay sẹo lồi cần bác sĩ da liễu" in many["summary"] and "sẹo lõm" not in few["summary"]


def test_unsure_nodule_alone_does_not_send_the_customer_to_a_doctor():
    """Nang / cục mà mô hình chưa chắc (dưới NODULE_SURE) vẫn được đếm nhưng không tự khuyên gặp bác sĩ."""
    lesions = {"front": {"papule": 3, "nodule": 1}}
    answers = {"oil": "none", "tight": "normal", "sensitive": "rarely"}
    unsure = finalize(_zones(), answers, {"chin": 4}, {"lesions": lesions, "sure_nodules": 0})
    assert unsure["lesions"]["nodular"] == 1 and unsure["see_doctor"] is False
    sure = finalize(_zones(), answers, {"chin": 4}, {"lesions": lesions, "sure_nodules": 1})
    assert sure["see_doctor"] is True and "giống nang / cục" in sure["summary"]


def test_acne_levels_follow_the_ministry_of_health_scale():
    """Thang Bộ Y tế (QĐ 75/2015), ngưỡng tổn thương viêm 15 / 50 quy về số nốt model đếm (x 1,1): 14 / 46; dưới 3 nốt
    coi như không thấy rõ. 27 nốt là mức vừa, không phải "ít"."""
    assert [acne_level(n) for n in (0, 2, 3, 13, 14, 27, 45, 46, 120)] == [
        "không thấy rõ", "không thấy rõ", "nhẹ", "nhẹ", "vừa", "vừa", "vừa", "nặng", "nặng"]
    assert [region_level(n) for n in (0, 1, 2, 4, 5, 15, 16)] == [
        "không thấy rõ", "không thấy rõ", "ít", "ít", "vừa", "vừa", "nhiều"]


# Kết luận
def _zones(t=0.0):
    return infer_zones({"forehead": t, "nose": t, "chin": t, "right_cheek": 0.0, "left_cheek": 0.0})


def test_finalize_combination_oily_with_acne_and_sensitivity():
    r = finalize(_zones(0.03), {"oil": "oily", "tight": "normal", "sensitive": "often"},
                 {"forehead": 6, "nose": 1, "chin": 8, "right_cheek": 3, "left_cheek": 0})
    assert r["skin_types"] == ["Da dầu/Hỗn hợp dầu", "Da mụn", "Da nhạy cảm"]
    assert r["display_type"] == "Da hỗn hợp thiên dầu, nhạy cảm"
    assert r["zones"]["T"]["label"] == "dầu" and r["zones"]["T"]["basis"] == "ảnh + câu trả lời"
    acne = next(c for c in r["concerns"] if c["id"] == "acne")
    assert acne["label"] == "Mụn trứng cá" and acne["level"] == "vừa"
    assert acne["regions"] == {"forehead": "vừa", "chin": "vừa", "right_cheek": "ít"}
    assert r["see_doctor"] is True                                          # Bộ Y tế: từ mức vừa cần bác sĩ điều trị


def test_a_few_spots_are_a_light_concern_but_not_acne_prone_skin():
    few = finalize(_zones(), {"oil": "none", "tight": "normal", "sensitive": "rarely"}, {"chin": 3, "forehead": 2})
    assert few["skin_types"] == ["Da thường/Mọi loại da"]                  # 5 nốt: chưa xếp loại da mụn
    assert next(c for c in few["concerns"] if c["id"] == "acne")["level"] == "nhẹ" and few["see_doctor"] is False
    clear = finalize(_zones(), {"oil": "none", "tight": "normal", "sensitive": "rarely"}, {"chin": 1, "nose": 1})
    assert not any(c["id"] == "acne" for c in clear["concerns"])           # 2 nốt: có thể là báo nhầm -> không nêu
    assert "không thấy dấu hiệu mụn rõ" in clear["summary"]


def test_finalize_dry_and_normal_and_doctor_flag():
    dry = finalize(_zones(), {"oil": "none", "tight": "dry", "sensitive": "rarely"}, {})
    assert dry["skin_types"] == ["Da khô/Hỗn hợp khô"] and dry["display_type"] == "Da khô"
    normal = finalize(_zones(), {"oil": "none", "tight": "normal", "sensitive": "sometimes"}, {})
    assert normal["skin_types"] == ["Da thường/Mọi loại da"]
    assert any(c["id"] == "reactive" for c in normal["concerns"])       # thỉnh thoảng kích ứng -> lưu ý, không gán loại
    many = finalize(_zones(), {"oil": "oily", "tight": "oily", "sensitive": "rarely"}, {"chin": 30, "forehead": 20})
    assert many["see_doctor"] is True and many["display_type"] == "Da dầu"
    assert "bác sĩ da liễu" in many["summary"]


def test_finalize_without_answers_uses_image_only_and_says_so():
    r = finalize(_zones(0.09), {}, {})
    assert r["skin_types"][0] == "Da dầu/Hỗn hợp dầu" and r["zones"]["T"]["basis"] == "ảnh"


def test_a_photo_with_little_detail_never_claims_there_is_no_acne():
    """Ảnh mờ / ở xa (độ nét < DETAIL_OK) làm mô hình bỏ sót nốt: không được nói "không thấy mụn" như thể đã thấy rõ."""
    answers = {"oil": "none", "tight": "normal", "sensitive": "rarely"}
    low = finalize(_zones(), answers, {"chin": 1}, quality={"sharpness": 47.0}, photos=["front"])
    assert low["capture"]["detail"] == "low" and low["capture"]["views"] == 1 and low["capture"]["notes"] == [
        "Ảnh hơi ít chi tiết nên mô hình có thể bỏ sót nốt mụn nhỏ.",
        "Có đủ 3 ảnh (nhìn thẳng, nghiêng trái, nghiêng phải) thì kết quả sẽ đầy đủ và chính xác hơn."]
    assert "chưa thể khẳng định" in low["summary"] and "không thấy dấu hiệu mụn rõ" not in low["summary"]
    good = finalize(_zones(), answers, {"chin": 1}, quality={"sharpness": 95.0}, photos=["front", "left", "right"])
    assert good["capture"] == {"views": 3, "photos": ["front", "left", "right"], "detail": "ok", "sharpness": 95.0, "notes": []}
    assert "Mô hình không thấy dấu hiệu mụn rõ trên ảnh." in good["summary"]
    many = finalize(_zones(), answers, {"chin": 20}, quality={"sharpness": 40.0}, photos=["front", "left", "right"])
    assert "số nốt thật có thể nhiều hơn" in many["summary"]


# Sẹo: chỉ giữ khung đủ chắc và không to hơn sẹo thật (rãnh cánh mũi trên ảnh cận hay bị khoanh nhầm thành sẹo to, điểm thấp)
def test_unsure_or_oversized_scars_are_dropped_but_acne_and_real_scars_stay():
    from chatbot.skin.analysis import keep_detection
    from chatbot.skin.classify import SCAR_MAX_SIZE, SCAR_MIN

    assert (SCAR_MIN, SCAR_MAX_SIZE) == (0.20, 0.05)
    assert not keep_detection("hypertrophic_scar", 0.18, 0.02)     # điểm thấp
    assert not keep_detection("hypertrophic_scar", 0.62, 0.09)     # to hơn mọi sẹo thật
    assert keep_detection("atrophic_scar", 0.20, 0.05)
    assert keep_detection("hypertrophic_scar", 0.62, 0.01)
    assert keep_detection("papule", 0.11, 0.09)                    # mụn giữ ngưỡng chung của model, không giới hạn cỡ
    assert keep_detection("pustule", 0.10, 0.08)


def test_closeup_keeps_only_sure_normal_sized_scars(monkeypatch):
    from chatbot.skin import analysis, models

    class Fake:
        names = ["closed_comedo", "open_comedo", "papule", "pustule", "nodule", "atrophic_scar", "hypertrophic_scar"]

        def detect(self, img):
            return [(100, 100, 370, 370, 0.18, 6),     # khung sẹo to, điểm thấp (kiểu rãnh cánh mũi)
                    (500, 500, 800, 800, 0.70, 6),     # sẹo to dù điểm cao
                    (900, 900, 940, 940, 0.60, 5),     # sẹo bình thường
                    (1200, 1200, 1230, 1230, 0.12, 2)]  # sẩn viêm điểm thấp vẫn giữ

    monkeypatch.setattr(models, "get_detector", lambda: Fake())
    monkeypatch.setattr(analysis, "skin_area", lambda img: None)          # chỉ xét luật sẹo ở test này
    skin = Image.new("RGB", (2250, 3000), (224, 172, 150))
    r = analysis._closeup(skin)
    assert sorted(d["kind"] for d in r["detections"]) == ["atrophic_scar", "papule"]
    assert r["count"] == 1


def test_unsure_or_oversized_nodules_are_dropped():
    """Môi trên ảnh cận từng bị khoanh thành nang / cục (điểm 0,168, cạnh 21 % ảnh)."""
    from chatbot.skin.analysis import keep_detection
    from chatbot.skin.classify import NODULE_MAX_SIZE, NODULE_MIN

    assert (NODULE_MIN, NODULE_MAX_SIZE) == (0.20, 0.15)
    assert not keep_detection("nodule", 0.168, 0.213)
    assert not keep_detection("nodule", 0.18, 0.05)
    assert not keep_detection("nodule", 0.45, 0.20)
    assert keep_detection("nodule", 0.25, 0.06)


def test_lesions_and_marks_off_the_skin_are_dropped_on_close_ups(monkeypatch):
    """Ảnh cận không có điểm mốc: môi, mắt, tóc, mũ từng bị khoanh thành mụn / sẹo / thâm. Chỉ giữ tâm nằm trên vùng da."""
    from chatbot.skin import analysis, models

    class Fake:
        names = ["closed_comedo", "open_comedo", "papule", "pustule", "nodule", "atrophic_scar", "hypertrophic_scar"]

        def detect(self, img):
            return [(100, 100, 130, 130, 0.60, 3),      # mụn mủ trên da
                    (100, 2000, 130, 2030, 0.60, 3)]    # "mụn mủ" trên môi

    area = np.zeros((3000, 2250), dtype=bool)
    area[:1500] = True                                  # nửa trên là da, nửa dưới là môi
    monkeypatch.setattr(models, "get_detector", lambda: Fake())
    monkeypatch.setattr(analysis, "skin_area", lambda img: area)
    img = Image.new("RGB", (2250, 3000), (224, 172, 150))
    r = analysis._closeup(img)
    assert [d["box"][1] for d in r["detections"]] == [round(100 / 3000, 4)] and r["count"] == 1
    marks = [{"kind": "red", "outline": [[0.1, 0.1], [0.12, 0.1], [0.11, 0.12]], "area": 0.001, "strength": 7.0},
             {"kind": "red", "outline": [[0.1, 0.8], [0.12, 0.8], [0.11, 0.82]], "area": 0.001, "strength": 8.0}]
    monkeypatch.setattr(analysis, "detect_marks", lambda img, xy, boxes: marks)
    kept = analysis._marks(img, None, r["detections"])
    assert [m["outline"][0][1] for m in kept] == [0.1]


def test_face_parser_labels_the_bundled_model_output_size():
    from chatbot.skin.parsing import get_parser

    parser = get_parser()
    assert parser is not None
    labels = parser.labels(Image.new("RGB", (300, 400), (224, 172, 150)))
    assert labels.shape == (400, 300) and labels.max() <= 18
