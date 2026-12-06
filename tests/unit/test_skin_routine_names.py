"""Hoạt chất mạnh bị loại theo TÊN sản phẩm khi dữ liệu thiếu node thành phần (serum "Retinol" từng lọt vào đặc trị buổi sáng)."""
import re

from chatbot.skin.routine import STRONG_ACTIVES, avoid_name_patterns, build_skin_routine


def _hits(patterns, name):
    return any(re.fullmatch(p, name) for p in patterns)


def test_strong_actives_are_caught_by_name_without_false_hits_on_vietnamese_words():
    pats = avoid_name_patterns(STRONG_ACTIVES)
    assert _hits(pats, "Tinh Chất Retinol Ngăn Lão Hoá Với Collagen Và Peptides Some By Mi Retinol Intense Reactivating Serum")
    assert _hits(pats, "Toner Tẩy Da Chết AHA BHA PHA 30 Days Miracle")
    assert _hits(pats, "Sữa Rửa Mặt Salicylic Acid 2%")
    assert not _hits(pats, "Kem Dưỡng Phục Hồi Da Pha Lê")          # "Pha" tiếng Việt không phải PHA
    assert not _hits(pats, "Gel Rửa Mặt Chiết Xuất Bí Đao Cocoon")
    assert avoid_name_patterns([]) == []


class _Graph:
    def __init__(self):
        self.calls = []

    def query(self, cypher, params):
        self.calls.append(params)
        return []


def test_morning_steps_send_the_name_filter_and_acid_steps_do_not():
    graph = _Graph()
    build_skin_routine(graph, ["Da dầu/Hỗn hợp dầu"], ["acne"])
    morning = [c for c in graph.calls if "Serum / Tinh chất" in c["categories"] and "Retinol" in c["avoid"]]
    assert morning and all(_hits(c["avoid_names"], "Serum Retinol 0.3%") for c in morning)
    evening = [c for c in graph.calls if "Trị mụn / Miếng dán mụn" in c["categories"]]
    assert evening and all(not _hits(c["avoid_names"], "Serum Retinol 0.3%") for c in evening)
