"""Tìm sản phẩm bằng ảnh và phân loại ảnh sản phẩm / ảnh da (model được thay bằng bản giả: test không tải mô hình)."""
import base64
import io

import numpy as np
import psycopg
from PIL import Image
from tests.api.test_api import API, login

from chatbot.core.config import get_settings
from chatbot.vision import products as V


def _image() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (400, 400), (230, 230, 240)).save(buf, "JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def test_index_search_keeps_the_best_photo_of_each_product():
    vectors = np.array([[1, 0], [0.9, 0.436], [0, 1], [0.6, 0.8]], dtype=np.float32)
    index = V.ImageIndex(vectors=vectors, product_ids=np.array(["SP1", "SP1", "SP2", "SP3"]))
    ranked = index.search(np.array([1, 0], dtype=np.float32), k=3)
    assert [p for p, _ in ranked] == ["SP1", "SP3", "SP2"] and ranked[0][1] == 1.0


def test_photos_shared_by_several_products_are_found():
    vectors = np.array([[1, 0], [1, 0], [0, 1], [0.6, 0.8]], dtype=np.float32)
    shared = V.shared_images(vectors, np.array(["SP1", "SP2", "SP2", "SP2"]))
    assert shared.tolist() == [True, True, False, False]      # ảnh trùng giữa SP1 và SP2; hai ảnh riêng của SP2 giữ lại
    keep = V.index_mask(vectors, np.array(["SP1", "SP2", "SP2", "SP2"]))
    assert keep.tolist() == [True, False, True, True]         # SP1 chỉ có ảnh dùng chung: vẫn giữ ảnh chính để tìm được


def test_index_built_with_another_model_is_refused(tmp_path):
    np.savez(tmp_path / V.INDEX_FILE, vectors=np.zeros((1, 2)), product_ids=np.array(["SP1"]), model="clip-ViT-B-32")
    V.load_index.cache_clear()
    try:
        V.load_index(tmp_path / V.INDEX_FILE)
        raise AssertionError("phải từ chối chỉ mục của model khác")
    except FileNotFoundError:
        pass
    finally:
        V.load_index.cache_clear()


def test_search_returns_candidate_cards_and_category(client, monkeypatch):
    from chatbot.api.routes import vision

    with psycopg.connect(get_settings().postgres_uri) as conn:
        ids = [r[0] for r in conn.execute("SELECT product_id FROM products WHERE is_active ORDER BY product_id LIMIT 3")]
    monkeypatch.setattr(vision, "find_products", lambda img, d, k=5: [(ids[0], 0.97), (ids[1], 0.81), (ids[2], 0.8)])
    h = login(client, None)
    r = client.post(f"{API}/vision/products", json={"image": _image()}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert "found" not in d                                # độ giống không đủ tin: khách tự chọn đúng sản phẩm
    assert [m["product_id"] for m in d["matches"]] == ids and d["matches"][0]["score"] == 0.97
    assert d["category"] and {"name", "price", "in_stock"} <= set(d["matches"][0])


def test_missing_index_and_unsafe_photos_are_refused(client, monkeypatch):
    from chatbot.api.routes import vision
    from chatbot.skin import safety

    def missing(img, d, k=5):
        raise FileNotFoundError("chưa có chỉ mục")

    monkeypatch.setattr(vision, "find_products", missing)
    h = login(client, None)
    r = client.post(f"{API}/vision/products", json={"image": _image()}, headers=h)
    assert r.status_code == 503 and r.json()["code"] == "IMAGE_INDEX_MISSING"

    class Flagged:
        def nsfw_probability(self, img):
            return 0.99

    monkeypatch.setattr(safety, "get_classifier", lambda: Flagged())
    r = client.post(f"{API}/vision/kind", json={"image": _image()}, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "UNSAFE_IMAGE"


def test_photo_kind(client, monkeypatch):
    from chatbot.api.routes import vision

    monkeypatch.setattr(vision, "is_product_photo", lambda img: True)
    h = login(client, None)
    assert client.post(f"{API}/vision/kind", json={"image": _image()}, headers=h).json() == {"kind": "product"}
    assert client.post(f"{API}/vision/kind", json={"image": "data:image/jpeg;base64,AAAA"}, headers=h).status_code == 422
