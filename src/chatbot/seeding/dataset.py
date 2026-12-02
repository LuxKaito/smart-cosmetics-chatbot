"""Bộ dữ liệu mà `chatbot seed` nạp, cùng định dạng với backend (`tools/seed/seed-data.js` của Smart-Cosmetics-Backend):
thư mục có `manifest.json` (phiên bản, số dòng, sha256 từng tệp) và các bảng NDJSON (mỗi dòng một bản ghi, có thể gzip).
Chatbot đọc phần `chatbot/` (products, product_variants, customers, orders kèm items).

Hai loại:
- Bộ dữ liệu thử `sample-data/` của repo này (CÓ trong git): 30 sản phẩm, 12 khách, 24 đơn tự soạn, cùng mã với bộ dữ liệu
  thử của backend. Backend sinh ra (`npx nx run catalog:sample-data`), không sửa tay.
- Bộ dữ liệu đầy đủ `data/seed-data/<phiên bản>/` của repo backend (KHÔNG có trong git vì có nội dung crawl), xuất từ
  database bằng `npx nx run catalog:seed-data-export -- --version vYYYY.MM.DD`.

Lệnh nạp phải ghi rõ bộ nào, không tự đoán: `chatbot seed --sample` (bộ dữ liệu thử) hoặc `chatbot seed --full` (bộ đầy đủ,
phiên bản mới nhất trong `SEED_DATA_DIR`, mặc định `data/seed-data/` của repo backend nằm cạnh: `../Smart-Cosmetics-Backend`
hoặc `../backend`; `--version vYYYY.MM.DD` để chọn phiên bản cũ hơn). Máy không có bộ đầy đủ thì `--full` báo lỗi.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath

from chatbot.core.config import REPO_ROOT

VERSION_PATTERN = re.compile(r"^v\d{4}\.\d{2}\.\d{2}(?:[.-][0-9A-Za-z]+)?$")
SAMPLE_DIR = REPO_ROOT / "sample-data"


def full_root() -> Path:
    """Thư mục chứa các phiên bản đầy đủ: SEED_DATA_DIR, không thì data/seed-data/ của repo backend nằm cạnh."""
    if os.environ.get("SEED_DATA_DIR"):
        return (REPO_ROOT / os.environ["SEED_DATA_DIR"]).resolve()
    candidates = [REPO_ROOT.parent / name / "data" / "seed-data" for name in ("Smart-Cosmetics-Backend", "backend")]
    return next((c.resolve() for c in candidates if c.is_dir()), candidates[0].resolve())


def _natural(name: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def full_versions(root: Path | None = None) -> list[str]:
    """Các phiên bản đầy đủ có trên máy (thư mục có manifest.json), cũ trước mới sau."""
    root = root or full_root()
    if not root.is_dir():
        return []
    names = [d.name for d in root.iterdir()
             if d.is_dir() and VERSION_PATTERN.match(d.name) and (d / "manifest.json").is_file()]
    return sorted(names, key=_natural)


def resolve_dataset(sample: bool, version: str | None = None) -> Path:
    """Thư mục bộ dữ liệu được chọn: bộ thử, hoặc bộ đầy đủ (phiên bản chỉ định, không thì mới nhất)."""
    if sample:
        if version:
            raise ValueError("--version chỉ dùng với bộ đầy đủ (--full).")
        return SAMPLE_DIR
    if version and not VERSION_PATTERN.match(version):
        raise ValueError(f"Phiên bản không hợp lệ: {version} (dạng vYYYY.MM.DD)")
    root = full_root()
    versions = full_versions(root)
    chosen = version or (versions[-1] if versions else None)
    if not chosen:
        raise RuntimeError(f"Máy này chưa có bộ dữ liệu đầy đủ ở {root}. Dùng --sample (bộ dữ liệu thử), hoặc chép thư mục "
                           "phiên bản vào data/seed-data/ của repo backend.")
    return root / chosen


def safe_relative(file: str) -> str:
    """Tên tệp trong manifest phải nằm trong thư mục bộ dữ liệu (không `..`, không tuyệt đối)."""
    path = PurePosixPath(str(file))
    if not str(file) or path.is_absolute() or ".." in path.parts or "\\" in str(file):
        raise ValueError(f"Tên tệp không hợp lệ trong manifest: {file}")
    return str(path)


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_manifest(folder: Path) -> dict | None:
    file = folder / "manifest.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None


def invalid_files(folder: Path, manifest: dict) -> list[str]:
    """Các tệp thiếu hoặc sai sha256 so với manifest."""
    bad = []
    for entry in manifest["files"]:
        file = folder / safe_relative(entry["path"])
        if not file.is_file() or sha256_of(file.read_bytes()) != entry["sha256"]:
            bad.append(entry["path"])
    return bad


def ensure_dataset(sample: bool, version: str | None = None) -> Path:
    """Thư mục bộ dữ liệu được chọn, đã kiểm đủ tệp và đúng sha256 theo manifest."""
    folder = resolve_dataset(sample, version)
    manifest = read_manifest(folder)
    if manifest is None:
        raise RuntimeError(f"Không có bộ dữ liệu ở {folder} (thiếu manifest.json).")
    if not sample and manifest.get("version") != folder.name:
        raise RuntimeError(f"{folder / 'manifest.json'} ghi phiên bản {manifest.get('version')}, cần {folder.name}.")
    bad = invalid_files(folder, manifest)
    if bad:
        raise RuntimeError(f"Bộ dữ liệu {manifest.get('version')} thiếu hoặc hỏng {len(bad)} tệp "
                           f"({', '.join(bad[:3])}) ở {folder}.")
    return folder


def describe(folder: Path) -> str:
    """Tên bộ dữ liệu để in ra: loại (thử / đầy đủ), phiên bản, thư mục."""
    manifest = read_manifest(folder) or {}
    kind = "Bộ dữ liệu thử" if manifest.get("sample") else "Bộ dữ liệu đầy đủ"
    return f"{kind} {manifest.get('version', folder.name)} ({folder})"


def read_ndjson(folder: Path, file: str) -> list[dict]:
    """Một tệp NDJSON (có thể gzip) của bộ dữ liệu -> danh sách bản ghi."""
    data = (folder / safe_relative(file)).read_bytes()
    if file.endswith(".gz"):
        data = gzip.decompress(data)
    return [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]


def read_table(folder: Path, name: str) -> list[dict]:
    """Bảng `name` (vd. `chatbot/products`) theo manifest, dù tệp là `.ndjson` hay `.ndjson.gz`."""
    manifest = read_manifest(folder) or {"files": []}
    for entry in manifest["files"]:
        if entry["path"] in (f"{name}.ndjson", f"{name}.ndjson.gz"):
            return read_ndjson(folder, entry["path"])
    raise RuntimeError(f"Bộ dữ liệu ở {folder} không có bảng {name}")
