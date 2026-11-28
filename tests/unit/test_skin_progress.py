"""Nhận xét tiến triển: chỉ so hai lần cùng cách đo, chỉ nói về mụn và loại da, lỗi Gemini thì dùng câu mẫu."""
from datetime import datetime

from chatbot.skin.explain import SkinExplanation
from chatbot.skin.progress import cache_key, facts, narrate, template

V_OLD, V_NEW = "glowlytics-v1", "luxberry-v4"


SCAN, CLOSE = ["front", "left", "right"], ["close-1"]


def row(day: int, total: int, photos: list[str] | None = None, version: str = V_NEW, skin: str = "Da hỗn hợp thiên dầu") -> dict:
    photos = photos or ["front"]
    return {"created_at": datetime(2026, 11, day, 9, 0), "photos": photos, "model_version": version,
            "result": {"display_type": skin, "acne_total": total, "concerns": [{"id": "redness", "label": "Vùng da đỏ", "level": "nhiều"}]}}


def test_fewer_than_two_analyses_has_nothing_to_compare():
    assert facts([]) is None and facts([row(1, 20)]) is None


def test_compares_latest_with_the_earliest_comparable_one():
    f = facts([row(1, 60), row(8, 30), row(15, 5)])
    assert f["lan_so_sanh"]["ngay"] == "01/11/2026" and f["lan_gan_nhat"]["ngay"] == "15/11/2026"
    assert (f["lan_so_sanh"]["muc_mun"], f["lan_gan_nhat"]["muc_mun"], f["xu_huong_mun"]) == ("nặng", "nhẹ", "giảm")
    text = template(f)
    assert "giảm từ mức nặng xuống mức nhẹ" in text and "01/11/2026" in text and "15/11/2026" in text
    assert "đỏ" not in text and "nếp nhăn" not in text                    # độ đỏ / nếp nhăn không dùng để nói xu hướng
    assert facts([row(1, 5), row(8, 30)])["xu_huong_mun"] == "tăng"
    assert "vẫn ở mức vừa" in template(facts([row(1, 14), row(8, 40)]))


def test_a_different_model_or_capture_method_is_not_a_baseline():
    f = facts([row(1, 2, version=V_OLD), row(8, 30)])                       # mô hình cũ đếm thiếu: "tăng" ở đây là giả
    assert f["lan_so_sanh"] is None and "xu_huong_mun" not in f
    assert "chưa so sánh được" in template(f)
    f = facts([row(1, 30), row(8, 12, photos=SCAN)])                        # một ảnh so với quét ba góc: cũng không so
    assert f["lan_so_sanh"] is None
    assert facts([row(1, 30), row(8, 3, photos=CLOSE)])["lan_so_sanh"] is None   # ảnh cận đếm trên một mảng da, không so với cả mặt
    f = facts([row(1, 2, version=V_OLD), row(5, 50, photos=SCAN), row(8, 30, photos=SCAN)])
    assert f["lan_so_sanh"]["ngay"] == "05/11/2026" and f["xu_huong_mun"] == "giảm"


def test_skin_type_change_is_reported_as_coming_from_the_answers():
    f = facts([row(1, 5, skin="Da khô"), row(8, 5, skin="Da thường")])
    assert "đổi từ da khô sang da thường (theo câu trả lời của bạn)" in template(f)


def test_narrate_uses_gemini_only_when_enabled_and_comparable_and_falls_back():
    f = facts([row(1, 60), row(8, 5)])
    calls = []

    def writer(messages):
        calls.append(messages[0][1])
        return SkinExplanation(text="Mụn của bạn đã giảm rõ so với ngày 01/11/2026. Kết quả chỉ để tham khảo.")

    assert narrate(f, use_gemini=False, writers=[writer]) == (template(f), "template") and not calls
    text, source = narrate(f, use_gemini=True, writers=[writer])
    assert source == "gemini" and "giảm" in text and "KHÔNG nhìn thấy ảnh" in calls[0] and "01/11/2026" in calls[0]

    def broken(_messages):
        raise RuntimeError("503")

    assert narrate(f, use_gemini=True, writers=[broken]) == (template(f), "template")
    no_base = facts([row(1, 2, version=V_OLD), row(8, 30)])
    assert narrate(no_base, use_gemini=True, writers=[writer])[1] == "template" and len(calls) == 1   # không có gì để diễn đạt


def test_cache_key_changes_with_the_compared_content_and_the_owner():
    a, b = facts([row(1, 60), row(8, 5)]), facts([row(1, 60), row(8, 30)])
    assert cache_key("KH1", a) == cache_key("KH1", a) and cache_key("KH1", a) != cache_key("KH1", b)
    assert cache_key("KH1", a) != cache_key("KH2", a)


def test_dates_use_shop_time_and_same_day_analyses_show_the_hour():
    from datetime import UTC

    late = {**row(18, 5), "created_at": datetime(2026, 11, 18, 20, 30, tzinfo=UTC)}        # 03:30 ngày 19/11 giờ Việt Nam
    later = {**row(18, 5), "created_at": datetime(2026, 11, 18, 21, 10, tzinfo=UTC)}
    f = facts([late, later])
    assert f["lan_so_sanh"]["ngay"] == "03:30 19/11/2026" and f["lan_gan_nhat"]["ngay"] == "04:10 19/11/2026"
    assert facts([row(1, 5), late])["lan_gan_nhat"]["ngay"] == "19/11/2026"
