"""Các bộ câu hỏi đóng băng. Mặc định dùng bộ mới nhất (v6, 200 câu); thêm `--dataset v5` (414 câu) hoặc `--dataset v4` trên dòng lệnh để
làm việc với các lần chạy cũ."""
import sys
from pathlib import Path


def dataset_path() -> Path:
    name = sys.argv[sys.argv.index("--dataset") + 1] if "--dataset" in sys.argv else "v6"
    return Path(__file__).with_name(f"chatbot_{name}.jsonl")


def meta_path() -> Path:
    return dataset_path().with_suffix(".meta.json")
