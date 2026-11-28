"""Các lớp tính năng bọc quanh agent lõi — mỗi lớp bật/tắt bằng cờ để agent lõi vẫn chạy khi tắt hết và bảng ablation
sinh ra tự nhiên.

    CHATBOT_FEATURES=rotate_keys,checkpoint,evaluator,memory,orders,booking     (không khai báo: bật hết)
    CHATBOT_FEATURES=                                                           (rỗng = chỉ agent lõi)
"""
from chatbot.core.config import ALL_FEATURES, get_settings

__all__ = ["ALL_FEATURES", "features", "on"]


def features() -> set[str]:
    return get_settings().features


def on(name: str) -> bool:
    return name in features()
